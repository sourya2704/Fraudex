"""
Connected inboxes: a company links the mailbox its invoices arrive in, and
FrauDex imports and fraud-checks every PDF / image attachment automatically.
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.core.audit import log_action
from app.core.dependencies import get_db, require_role
from app.mail import ingest
from app.mail.crypto import encrypt_password
from app.models.mailbox import EmailIngestion, MailboxConnection
from app.models.user import User

router = APIRouter(prefix="/mailboxes", tags=["Connected inboxes"])

_ROLES = ("ADMIN", "FINANCE_MANAGER")


class MailboxCreate(BaseModel):
    email: EmailStr
    # Gmail: an App Password (Google account → Security → 2-Step Verification → App passwords)
    password: str = Field(min_length=1, max_length=256)
    # Only needed for providers FrauDex doesn't recognise (e.g. a company domain).
    imap_host: Optional[str] = Field(default=None, max_length=255)
    imap_port: int = Field(default=993, ge=1, le=65535)
    username: Optional[str] = Field(default=None, max_length=255)
    folder: str = Field(default="INBOX", min_length=1, max_length=255)


class MailboxUpdate(BaseModel):
    enabled: bool


def _out(m: MailboxConnection) -> dict:
    return {
        "id": m.id, "email": m.email, "imap_host": m.imap_host, "imap_port": m.imap_port,
        "folder": m.folder, "enabled": m.enabled, "owner_id": m.user_id,
        "owner_name": m.owner.name if m.owner else None,
        "last_checked_at": m.last_checked_at.isoformat() if m.last_checked_at else None,
        "last_error": m.last_error, "invoices_imported": m.invoices_imported or 0,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


def _get_owned(db: Session, mailbox_id: int, user: User) -> MailboxConnection:
    mailbox = db.get(MailboxConnection, mailbox_id)
    # Admins manage every inbox; a finance manager only their own.
    if mailbox is None or (user.role != "ADMIN" and mailbox.user_id != user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inbox not found")
    return mailbox


@router.get("/")
def list_mailboxes(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*_ROLES)),
):
    query = db.query(MailboxConnection)
    if current_user.role != "ADMIN":
        query = query.filter(MailboxConnection.user_id == current_user.id)
    return [_out(m) for m in query.order_by(MailboxConnection.id).all()]


@router.post("/", status_code=status.HTTP_201_CREATED)
def connect_mailbox(
    body: MailboxCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*_ROLES)),
):
    address = body.email.lower()
    host = (body.imap_host or "").strip() or ingest.imap_host_for(address)
    if not host:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unknown email provider: enter its IMAP server (e.g. imap.gmail.com for Google Workspace).",
        )
    if db.query(MailboxConnection.id).filter(
        MailboxConnection.user_id == current_user.id, MailboxConnection.email == address
    ).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This inbox is already connected")

    username = (body.username or "").strip() or address
    password = body.password.replace(" ", "") if host == "imap.gmail.com" else body.password
    # Check the login now, so a wrong password is reported here and not later.
    try:
        client = ingest.connect(host, body.imap_port, username, password)
        client.logout()
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=ingest.friendly_error(e))

    mailbox = MailboxConnection(
        user_id=current_user.id, email=address, imap_host=host, imap_port=body.imap_port,
        username=username, password_encrypted=encrypt_password(password), folder=body.folder,
    )
    db.add(mailbox)
    db.flush()
    log_action(db, action="MAILBOX_CONNECTED", user_id=current_user.id,
               detail={"mailbox_id": mailbox.id, "email": address, "host": host})
    db.commit()
    db.refresh(mailbox)
    return _out(mailbox)


@router.patch("/{mailbox_id}")
def update_mailbox(
    mailbox_id: int,
    body: MailboxUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*_ROLES)),
):
    mailbox = _get_owned(db, mailbox_id, current_user)
    mailbox.enabled = body.enabled
    db.commit()
    db.refresh(mailbox)
    return _out(mailbox)


@router.delete("/{mailbox_id}", status_code=status.HTTP_204_NO_CONTENT)
def disconnect_mailbox(
    mailbox_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*_ROLES)),
):
    mailbox = _get_owned(db, mailbox_id, current_user)
    log_action(db, action="MAILBOX_DISCONNECTED", user_id=current_user.id,
               detail={"mailbox_id": mailbox.id, "email": mailbox.email})
    # Imported invoices stay; only the connection and its import log go.
    db.query(EmailIngestion).filter(EmailIngestion.mailbox_id == mailbox.id).delete()
    db.delete(mailbox)
    db.commit()
    return None


@router.post("/{mailbox_id}/sync")
def sync_now(
    mailbox_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*_ROLES)),
):
    mailbox = _get_owned(db, mailbox_id, current_user)
    try:
        result = ingest.sync_mailbox(db, mailbox)
    except ingest.MailboxBusy as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    db.refresh(mailbox)
    return {"result": result, "mailbox": _out(mailbox)}


@router.get("/{mailbox_id}/activity")
def mailbox_activity(
    mailbox_id: int,
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*_ROLES)),
):
    mailbox = _get_owned(db, mailbox_id, current_user)
    rows = (db.query(EmailIngestion).filter(EmailIngestion.mailbox_id == mailbox.id)
            .order_by(EmailIngestion.id.desc()).limit(min(max(limit, 1), 200)).all())
    return [{
        "id": r.id, "invoice_id": r.invoice_id, "sender": r.sender, "subject": r.subject,
        "received_at": r.received_at.isoformat() if r.received_at else None,
        "attachment_name": r.attachment_name, "status": r.status,
        "risk_level": r.risk_level, "risk_score": r.risk_score, "error": r.error,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    } for r in rows]
