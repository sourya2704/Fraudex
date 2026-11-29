"""Two companies on one FrauDex: neither ever sees the other's data."""

import os

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

from app.database.migrations import run_migrations
from app.main import app
from app.models.organization import Organization

SAMPLES = os.path.join(os.path.dirname(__file__), "..", "..", "sample_invoices")


def _signup(client, company, email):
    r = client.post("/users/", json={"name": f"{company} Owner", "email": email,
                                     "password": "pw123456", "company_name": company})
    assert r.status_code == 201, r.text
    token = client.post("/auth/login", json={"email": email, "password": "pw123456"}).json()["access_token"]
    client.cookies.clear()
    return {"Authorization": f"Bearer {token}"}


def _upload_and_check(client, h, filename="invoice_1_normal.pdf"):
    with open(os.path.join(SAMPLES, filename), "rb") as f:
        r = client.post("/invoices/upload", files={"file": (filename, f, "application/pdf")}, headers=h)
    assert r.status_code == 201, r.text
    invoice_id = r.json()["id"]
    assert client.post(f"/invoices/{invoice_id}/extract", headers=h).status_code == 200
    result = client.post(f"/invoices/{invoice_id}/detect-fraud", headers=h).json()
    return invoice_id, result


def test_signup_creates_a_company_with_its_owner_as_admin(db):
    client = TestClient(app)
    h = _signup(client, "Acme Pvt Ltd", "owner@acme.example")
    me = client.get("/auth/me", headers=h).json()
    assert me["role"] == "ADMIN" and me["organization_name"] == "Acme Pvt Ltd"
    assert me["is_platform_admin"] is False
    assert db.query(Organization).count() == 1


def test_companies_never_see_each_other(db):
    client = TestClient(app)
    a = _signup(client, "Acme", "a@acme.example")
    b = _signup(client, "Beta", "b@beta.example")

    a_invoice, _ = _upload_and_check(client, a)
    b_invoice, b_result = _upload_and_check(client, b)

    # The same supplier (same GSTIN, same invoice number) billed both companies:
    # each company gets its own vendor, and B's copy is not a "duplicate" of A's.
    assert not any(f["code"] == "DUPLICATE_INVOICE" for f in b_result["fraud_flags"])
    a_vendor = client.get(f"/invoices/{a_invoice}", headers=a).json()["vendor_id"]
    b_vendor = client.get(f"/invoices/{b_invoice}", headers=b).json()["vendor_id"]
    assert a_vendor and b_vendor and a_vendor != b_vendor

    assert [i["id"] for i in client.get("/invoices/", headers=a).json()] == [a_invoice]
    assert [i["id"] for i in client.get("/invoices/", headers=b).json()] == [b_invoice]
    assert client.get(f"/invoices/{b_invoice}", headers=a).status_code == 404
    assert client.post(f"/invoices/{b_invoice}/detect-fraud", headers=a).status_code == 404
    assert client.delete(f"/invoices/{b_invoice}", headers=a).status_code == 404

    assert [v["id"] for v in client.get("/vendors/", headers=a).json()] == [a_vendor]
    assert client.get(f"/vendors/{b_vendor}", headers=a).status_code == 404
    assert [v["id"] for v in client.get("/vendor-insights/", headers=a).json()] == [a_vendor]
    assert client.get(f"/vendor-insights/{b_vendor}", headers=a).status_code == 404

    assert client.get("/fraud/statistics", headers=a).json()["total_invoices_analyzed"] == 1
    audit = client.get("/audit/", headers=a).json()
    rows = audit["logs"] if isinstance(audit, dict) else audit
    assert rows and all(r.get("invoice_id") in (None, a_invoice) for r in rows)

    # The same invoice again in company A is still caught as a duplicate.
    _, again = _upload_and_check(client, a)
    assert any(f["code"] == "DUPLICATE_INVOICE" for f in again["fraud_flags"])


def test_admin_manages_only_their_own_team(db):
    client = TestClient(app)
    a = _signup(client, "Acme", "a@acme.example")
    b = _signup(client, "Beta", "b@beta.example")

    r = client.post("/users/", json={"name": "Fin", "email": "fin@acme.example", "password": "pw123456",
                                     "role": "FINANCE_MANAGER"}, headers=a)
    assert r.status_code == 201 and r.json()["role"] == "FINANCE_MANAGER"
    fin = r.json()
    assert sorted(m["email"] for m in client.get("/users/", headers=a).json()) == ["a@acme.example", "fin@acme.example"]
    assert [m["email"] for m in client.get("/users/", headers=b).json()] == ["b@beta.example"]

    # B can't touch A's member; A can change and remove them.
    assert client.patch(f"/users/{fin['id']}", json={"role": "ADMIN"}, headers=b).status_code == 404
    assert client.delete(f"/users/{fin['id']}", headers=b).status_code == 404
    assert client.patch(f"/users/{fin['id']}", json={"role": "EMPLOYEE"}, headers=a).json()["role"] == "EMPLOYEE"

    # The member sees company A's (empty) data, and cannot add people.
    token = client.post("/auth/login", json={"email": "fin@acme.example", "password": "pw123456"}).json()["access_token"]
    client.cookies.clear()
    hf = {"Authorization": f"Bearer {token}"}
    assert client.get("/auth/me", headers=hf).json()["organization_name"] == "Acme"
    assert client.post("/users/", json={"name": "X", "email": "x@acme.example", "password": "pw123456"},
                       headers=hf).status_code == 403
    assert client.delete(f"/users/{fin['id']}", headers=a).status_code == 204


def test_only_the_platform_admin_changes_the_shared_model(db):
    client = TestClient(app)
    a = _signup(client, "Acme", "a@acme.example")
    assert client.post("/ml/rollback", headers=a).status_code == 403
    assert client.post("/ml/retrain", headers=a).status_code == 403
    assert client.get("/ml/status", headers=a).status_code == 200


def test_company_policies_are_private_and_built_ins_are_protected(db):
    from app.rag.default_policies import load_default_policies
    load_default_policies(db)
    client = TestClient(app)
    a = _signup(client, "Acme", "a@acme.example")
    b = _signup(client, "Beta", "b@beta.example")

    files = {"file": ("acme-policy.txt", b"Acme pays vendors only against a signed purchase order.", "text/plain")}
    assert client.post("/knowledge/upload", files=files, headers=a).status_code == 200
    a_docs = {d["document_name"] for d in client.get("/knowledge/", headers=a).json()}
    b_docs = {d["document_name"] for d in client.get("/knowledge/", headers=b).json()}
    assert "acme-policy.txt" in a_docs and "acme-policy.txt" not in b_docs
    assert "GST Tax Rules India" in a_docs and "GST Tax Rules India" in b_docs

    assert client.delete("/knowledge/GST Tax Rules India", headers=a).json()["deleted_chunks"] == 0
    assert client.delete("/knowledge/acme-policy.txt", headers=b).json()["deleted_chunks"] == 0
    assert "GST Tax Rules India" in {d["document_name"] for d in client.get("/knowledge/", headers=b).json()}


def test_migration_moves_existing_data_into_the_platform_company(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    with engine.begin() as conn:
        # The schema before companies existed (only the parts the migration touches).
        conn.execute(text("CREATE TABLE organizations (id INTEGER PRIMARY KEY, name VARCHAR(255) NOT NULL, "
                          "is_platform BOOLEAN NOT NULL DEFAULT 0, created_at DATETIME)"))
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR(255))"))
        conn.execute(text("CREATE TABLE vendors (id INTEGER PRIMARY KEY, tax_id VARCHAR(100))"))
        conn.execute(text("CREATE UNIQUE INDEX ix_vendors_tax_id ON vendors (tax_id)"))
        conn.execute(text("CREATE TABLE invoices (id INTEGER PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE mailbox_connections (id INTEGER PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE knowledge_chunks (id INTEGER PRIMARY KEY)"))
        conn.execute(text("INSERT INTO users (email) VALUES ('old@x.io')"))
        conn.execute(text("INSERT INTO vendors (tax_id) VALUES ('27AAAAA0000A1Z5')"))
        conn.execute(text("INSERT INTO invoices (id) VALUES (1), (2)"))
        conn.execute(text("INSERT INTO knowledge_chunks (id) VALUES (1)"))

    run_migrations(engine)
    run_migrations(engine)  # idempotent

    with engine.connect() as conn:
        orgs = conn.execute(text("SELECT id, name, is_platform FROM organizations")).all()
        assert len(orgs) == 1 and orgs[0][1] == "FrauDex Demo" and orgs[0][2]
        org = orgs[0][0]
        for table in ("users", "vendors", "invoices"):
            assert conn.execute(text(f"SELECT COUNT(*) FROM {table} WHERE organization_id = :o"), {"o": org}).scalar() >= 1
        assert conn.execute(text("SELECT organization_id FROM knowledge_chunks")).scalar() is None
        # Another company may now register the same GSTIN.
        conn.execute(text("INSERT INTO organizations (name, is_platform) VALUES ('Other', 0)"))
        conn.execute(text("INSERT INTO vendors (tax_id, organization_id) VALUES ('27AAAAA0000A1Z5', 2)"))
    indexes = {i["name"]: i["unique"] for i in inspect(engine).get_indexes("vendors")}
    assert indexes["ix_vendors_tax_id"] in (False, 0) and indexes["uq_vendor_org_tax_id"] in (True, 1)
