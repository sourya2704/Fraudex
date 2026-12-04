"""
Company (organization) isolation.

Every request made by a logged-in user tags its database session with the
user's organization (`set_tenant`). Two SQLAlchemy hooks then do the rest:

- `do_orm_execute` adds "belongs to this organization" to every ORM SELECT
  of a company-owned table, including joins, aggregates and relationship
  loads. Tables without their own organization column (fraud results,
  reviews, line items, audit log, ...) are limited through the invoice,
  vendor, user or mailbox they belong to.
- `before_flush` stamps new rows with the organization.

A session without a tenant (startup, training, background jobs that set one
per item) is not filtered. Raw SQL (`text(...)`) and bulk UPDATE/DELETE are
not filtered either: those must filter by an id that is already scoped.
"""

from sqlalchemy import event, or_, select
from sqlalchemy.orm import Session, with_loader_criteria

_KEY = "organization_id"
_UNSET = object()


def set_tenant(db: Session, organization_id) -> None:
    db.info[_KEY] = organization_id


def clear_tenant(db: Session) -> None:
    db.info.pop(_KEY, None)


def current_tenant(db: Session):
    """The session's organization id, or None when the session is not limited."""
    value = db.info.get(_KEY, _UNSET)
    return None if value is _UNSET else value


def _eq(column, org):
    return column.is_(None) if org is None else column == org


def _criteria(org):
    from app.models.ai_fraud_analysis import AIFraudAnalysis
    from app.models.audit_log import AuditLog
    from app.models.fraud_detection_result import FraudDetectionResult
    from app.models.invoice import Invoice
    from app.models.invoice_item import InvoiceItem
    from app.models.invoice_review import InvoiceReview
    from app.models.knowledge_chunk import KnowledgeChunk
    from app.models.mailbox import EmailIngestion, MailboxConnection
    from app.models.user import User
    from app.models.vendor import Vendor
    from app.models.vendor_stats import VendorStats

    invoices = select(Invoice.id).where(_eq(Invoice.organization_id, org))
    users = select(User.id).where(_eq(User.organization_id, org))
    vendors = select(Vendor.id).where(_eq(Vendor.organization_id, org))
    mailboxes = select(MailboxConnection.id).where(_eq(MailboxConnection.organization_id, org))

    return [
        (User, _eq(User.organization_id, org)),
        (Vendor, _eq(Vendor.organization_id, org)),
        (Invoice, _eq(Invoice.organization_id, org)),
        (MailboxConnection, _eq(MailboxConnection.organization_id, org)),
        # Built-in policies (no organization) are shared by everyone.
        (KnowledgeChunk, or_(KnowledgeChunk.organization_id.is_(None), KnowledgeChunk.organization_id == org)),
        (FraudDetectionResult, FraudDetectionResult.invoice_id.in_(invoices)),
        (InvoiceReview, InvoiceReview.invoice_id.in_(invoices)),
        (AIFraudAnalysis, AIFraudAnalysis.invoice_id.in_(invoices)),
        (InvoiceItem, InvoiceItem.invoice_id.in_(invoices)),
        (VendorStats, VendorStats.vendor_id.in_(vendors)),
        (EmailIngestion, EmailIngestion.mailbox_id.in_(mailboxes)),
        (AuditLog, or_(AuditLog.user_id.in_(users), AuditLog.invoice_id.in_(invoices))),
    ]


@event.listens_for(Session, "do_orm_execute")
def _limit_to_tenant(state):
    org = state.session.info.get(_KEY, _UNSET)
    if (org is _UNSET or not state.is_select or state.is_column_load
            or state.is_relationship_load):
        return
    state.statement = state.statement.options(*(
        with_loader_criteria(model, clause, include_aliases=True)
        for model, clause in _criteria(org)
    ))


@event.listens_for(Session, "before_flush")
def _stamp_new_rows(session, flush_context, instances):
    org = session.info.get(_KEY, _UNSET)
    if org is _UNSET or org is None:
        return
    for obj in session.new:
        if hasattr(obj, _KEY) and getattr(obj, _KEY) is None:
            setattr(obj, _KEY, org)


def platform_organization(db: Session):
    """The deployment's own organization (demo data, fraud-model admins), created on first use."""
    from app.models.organization import Organization

    org = db.query(Organization).filter(Organization.is_platform.is_(True)).order_by(Organization.id).first()
    if org is None:
        org = Organization(name="FrauDex Demo", is_platform=True)
        db.add(org)
        db.flush()
    return org
