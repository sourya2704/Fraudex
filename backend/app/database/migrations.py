"""
Small, idempotent schema upgrades run on every start, after create_all.

create_all only creates missing tables, so columns added to existing tables
are added here. Safe to run any number of times, on PostgreSQL and SQLite.
"""

from sqlalchemy import inspect, text

# Tables that gained organization_id when companies were separated.
_ORG_TABLES = ("users", "vendors", "invoices", "mailbox_connections", "knowledge_chunks")
# Rows that existed before then belong to the platform (demo) organization.
# Knowledge chunks stay shared (NULL = built-in policy).
_BACKFILL_TABLES = ("users", "vendors", "invoices", "mailbox_connections")


def _add_organization_columns(conn) -> None:
    inspector = inspect(conn)
    tables = set(inspector.get_table_names())
    for table in _ORG_TABLES:
        if table not in tables:
            continue
        if "organization_id" in {c["name"] for c in inspector.get_columns(table)}:
            continue
        conn.execute(text(
            f"ALTER TABLE {table} ADD COLUMN organization_id INTEGER "
            f"REFERENCES organizations(id) ON DELETE CASCADE"
        ))
        conn.execute(text(
            f"CREATE INDEX IF NOT EXISTS ix_{table}_organization_id ON {table} (organization_id)"
        ))


def _vendor_gstin_unique_per_organization(conn) -> None:
    """A GSTIN used to be unique across the whole system; now per organization."""
    for index in inspect(conn).get_indexes("vendors"):
        if index["name"] == "ix_vendors_tax_id" and index.get("unique"):
            conn.execute(text("DROP INDEX ix_vendors_tax_id"))
            conn.execute(text("CREATE INDEX ix_vendors_tax_id ON vendors (tax_id)"))
    conn.execute(text(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_vendor_org_tax_id ON vendors (organization_id, tax_id)"
    ))


def _backfill_platform_organization(conn) -> None:
    orphans = any(
        conn.execute(text(f"SELECT 1 FROM {t} WHERE organization_id IS NULL LIMIT 1")).first()
        for t in _BACKFILL_TABLES
    )
    if not orphans:
        return
    row = conn.execute(text(
        "SELECT id FROM organizations WHERE is_platform = :yes ORDER BY id LIMIT 1"
    ), {"yes": True}).first()
    if row is None:
        conn.execute(text(
            "INSERT INTO organizations (name, is_platform) VALUES (:name, :yes)"
        ), {"name": "FrauDex Demo", "yes": True})
        row = conn.execute(text(
            "SELECT id FROM organizations WHERE is_platform = :yes ORDER BY id LIMIT 1"
        ), {"yes": True}).first()
    for table in _BACKFILL_TABLES:
        conn.execute(text(f"UPDATE {table} SET organization_id = :org WHERE organization_id IS NULL"),
                     {"org": row[0]})


def run_migrations(engine) -> None:
    with engine.begin() as conn:
        _add_organization_columns(conn)
        _vendor_gstin_unique_per_organization(conn)
        _backfill_platform_organization(conn)
