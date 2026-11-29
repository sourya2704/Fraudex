"""
Read new emails from one connected inbox and turn their invoice attachments
into checked invoices.

For each new message (IMAP UID above the stored position) every PDF / PNG /
JPEG attachment is saved, extracted, linked to a vendor and fraud-checked
(rules + ML) exactly like a manual upload. The inbox owner gets one
notification per invoice; high and critical risk also go to every admin and,
when SMTP is configured, to the owner by email.

The IMAP client is created by `connect` (imaplib), which tests replace with a
fake, so this module never needs a real mail server to be tested.
"""

import email
import imaplib
import os
import smtplib
import threading
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.policy import default as default_policy
from email.utils import parsedate_to_datetime, parseaddr

from sqlalchemy.orm import Session

from app.api.invoices import extract_into_invoice, run_and_store_detection
from app.core.audit import log_action
from app.core.notifications import notify, notify_all_admins
from app.core.tenancy import clear_tenant, set_tenant
from app.core.storage import ALLOWED_EXTENSIONS, MAX_FILE_SIZE, build_stored_path, ensure_storage_dir
from app.extraction import ExtractionError
from app.mail.crypto import decrypt_password
from app.models.invoice import Invoice, InvoiceStatus
from app.models.mailbox import EmailIngestion, MailboxConnection

# On the first check, look this far back so recent invoices are picked up.
INITIAL_LOOKBACK_DAYS = int(os.getenv("MAIL_INITIAL_LOOKBACK_DAYS", "7"))
# Bounds one check; the rest are read on the next one.
MAX_MESSAGES_PER_SYNC = int(os.getenv("MAIL_MAX_MESSAGES_PER_SYNC", "25"))
IMAP_TIMEOUT_SECONDS = 30

# IMAP server for common providers, from the address's domain.
KNOWN_IMAP_HOSTS = {
    "gmail.com": "imap.gmail.com",
    "googlemail.com": "imap.gmail.com",
    "outlook.com": "outlook.office365.com",
    "hotmail.com": "outlook.office365.com",
    "live.com": "outlook.office365.com",
    "yahoo.com": "imap.mail.yahoo.com",
    "yahoo.co.in": "imap.mail.yahoo.com",
    "zoho.com": "imap.zoho.com",
    "zoho.in": "imap.zoho.in",
    "icloud.com": "imap.mail.me.com",
    "me.com": "imap.mail.me.com",
}

# Content types mail clients use for attachments whose type they don't know.
_GENERIC_TYPES = {"application/octet-stream", "application/x-pdf", "binary/octet-stream"}

# One check per mailbox at a time (the poller and "Check now" share these).
_locks: dict[int, threading.Lock] = {}
_locks_guard = threading.Lock()


_NO_TENANT = object()


class MailboxBusy(Exception):
    pass


def imap_host_for(address: str) -> str | None:
    domain = address.rsplit("@", 1)[-1].lower()
    return KNOWN_IMAP_HOSTS.get(domain)


def connect(host: str, port: int, username: str, password: str):
    """Log in over SSL; raises imaplib.IMAP4.error on bad credentials."""
    client = imaplib.IMAP4_SSL(host, port, timeout=IMAP_TIMEOUT_SECONDS)
    try:
        client.login(username, password)
    except Exception:
        try:
            client.logout()
        except Exception:
            pass
        raise
    return client


def friendly_error(e: Exception) -> str:
    if isinstance(e, imaplib.IMAP4.error):
        return ("Login failed: check the email and app password "
                "(Gmail needs 2-Step Verification and an App Password, not your normal password).")
    if isinstance(e, (TimeoutError, OSError)):
        return f"Could not reach the mail server: {e}"
    return f"{type(e).__name__}: {e}"


def _quote(folder: str) -> str:
    return f'"{folder}"' if " " in folder and not folder.startswith('"') else folder


def _new_uids(client, mailbox: MailboxConnection) -> list[int]:
    typ, _ = client.select(_quote(mailbox.folder), readonly=True)
    if typ != "OK":
        raise RuntimeError(f"Cannot open folder {mailbox.folder!r}")
    _, validity = client.response("UIDVALIDITY")
    validity = (validity[0].decode() if validity and validity[0] else None)
    if validity != mailbox.uid_validity:
        # New folder identity (or first check): start over from the look-back date.
        mailbox.uid_validity = validity
        mailbox.last_uid = None

    if mailbox.last_uid is None:
        since = (datetime.now(timezone.utc) - timedelta(days=INITIAL_LOOKBACK_DAYS)).strftime("%d-%b-%Y")
        typ, data = client.uid("SEARCH", None, "SINCE", since)
    else:
        typ, data = client.uid("SEARCH", None, "UID", f"{mailbox.last_uid + 1}:*")
    if typ != "OK":
        raise RuntimeError("Mailbox search failed")
    uids = sorted(int(u) for u in (data[0] or b"").split())
    # "n:*" always returns the newest message, even when it is older than n.
    if mailbox.last_uid is not None:
        uids = [u for u in uids if u > mailbox.last_uid]
    return uids[:MAX_MESSAGES_PER_SYNC]


def _fetch(client, uid: int) -> email.message.EmailMessage | None:
    # BODY.PEEK leaves the message unread in the user's mail app.
    typ, data = client.uid("FETCH", str(uid), "(BODY.PEEK[])")
    if typ != "OK":
        return None
    raw = next((part[1] for part in data if isinstance(part, tuple)), None)
    return email.message_from_bytes(raw, policy=default_policy) if raw else None


def _invoice_attachments(message) -> list[tuple[str, bytes]]:
    found = []
    for part in message.iter_attachments():
        name = part.get_filename() or ""
        ext = os.path.splitext(name)[1].lower()
        ctype = part.get_content_type()
        if ext not in ALLOWED_EXTENSIONS:
            continue
        if ctype not in ALLOWED_EXTENSIONS[ext] and ctype not in _GENERIC_TYPES:
            continue
        found.append((name, part.get_payload(decode=True) or b""))
    return found


def _received_at(message):
    try:
        return parsedate_to_datetime(message["Date"]) if message["Date"] else None
    except (TypeError, ValueError):
        return None


def _import_attachment(db: Session, mailbox: MailboxConnection, message, message_id: str,
                       name: str, content: bytes) -> EmailIngestion:
    sender = str(message["From"] or "")[:512]
    record = EmailIngestion(
        mailbox_id=mailbox.id, message_id=message_id, sender=sender,
        subject=str(message["Subject"] or "")[:1000], received_at=_received_at(message),
        attachment_name=name[:512], status="PROCESSING",
    )
    db.add(record)

    if not content or len(content) > MAX_FILE_SIZE:
        record.status = "SKIPPED"
        record.error = "Empty attachment" if not content else (
            f"Larger than {MAX_FILE_SIZE // (1024 * 1024)} MB")
        db.commit()
        return record

    ensure_storage_dir()
    path, _ = build_stored_path(name)
    with open(path, "wb") as f:
        f.write(content)

    invoice = Invoice(uploaded_by=mailbox.user_id, status=InvoiceStatus.DOCUMENTS_UPLOADED.value,
                      document_path=path)
    db.add(invoice)
    db.flush()
    record.invoice_id = invoice.id
    log_action(db, action="INVOICE_UPLOADED", user_id=mailbox.user_id, invoice_id=invoice.id,
               detail={"filename": name, "size_bytes": len(content), "source": "email",
                       "mailbox": mailbox.email, "from": parseaddr(sender)[1]})
    db.commit()

    try:
        extract_into_invoice(db, invoice, mailbox.user_id)
    except ExtractionError as e:
        record.status = "FAILED"
        record.error = str(e)[:1000]
        db.commit()
        return record

    result, _ = run_and_store_detection(db, invoice)
    log_action(db, action="FRAUD_CHECK_RUN", user_id=mailbox.user_id, invoice_id=invoice.id,
               detail={"risk_score": result["risk_score"], "risk_level": result["risk_level"],
                       "source": "email"})
    record.status = "PROCESSED"
    record.risk_level = result["risk_level"]
    record.risk_score = result["risk_score"]
    mailbox.invoices_imported = (mailbox.invoices_imported or 0) + 1

    who = parseaddr(sender)[1] or sender or "unknown sender"
    summary = (f"Invoice #{invoice.id} ({name}) from {who}: "
               f"{result['risk_level']} risk ({result['risk_score']:.0f}/100)")
    notify(db, user_id=mailbox.user_id, type="INVOICE_FROM_EMAIL",
           title="Invoice received by email", message=summary, invoice_id=invoice.id)
    if result["risk_level"] in ("HIGH", "CRITICAL"):
        notify_all_admins(db, type=f"FRAUD_{result['risk_level']}",
                          title=f"{result['risk_level'].title()}-risk invoice arrived by email",
                          message=summary, invoice_id=invoice.id, exclude_user_id=mailbox.user_id)
    db.commit()
    return record


def _send_alert_email(to_address: str, records: list[EmailIngestion]) -> None:
    """Email the owner about high-risk invoices, when SMTP is configured."""
    user, password = os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD")
    if not (user and password and to_address):
        return
    msg = EmailMessage()
    msg["Subject"] = f"FrauDex: {len(records)} high-risk invoice(s) received"
    msg["From"] = os.getenv("SMTP_FROM", user)
    msg["To"] = to_address
    lines = [f"- Invoice #{r.invoice_id} ({r.attachment_name}) from {r.sender}: "
             f"{r.risk_level} risk ({r.risk_score:.0f}/100)" for r in records]
    msg.set_content("These invoices arrived in your connected inbox and were flagged:\n\n"
                    + "\n".join(lines) + "\n\nOpen FrauDex to review them before paying.")
    try:
        with smtplib.SMTP(os.getenv("SMTP_HOST", "smtp.gmail.com"), int(os.getenv("SMTP_PORT", "587")),
                          timeout=20) as server:
            server.starttls()
            server.login(user, password)
            server.send_message(msg)
    except Exception as e:
        print(f"[mail] alert email failed: {type(e).__name__}: {e}")


def sync_mailbox(db: Session, mailbox: MailboxConnection, connect_fn=None) -> dict:
    """
    Import invoices from new messages. Returns {"messages", "invoices", "failed",
    "skipped", "error"}; a connection or login problem is stored on the mailbox
    and returned as "error" rather than raised.
    """
    with _locks_guard:
        lock = _locks.setdefault(mailbox.id, threading.Lock())
    if not lock.acquire(blocking=False):
        raise MailboxBusy("This inbox is already being checked")

    summary = {"messages": 0, "invoices": 0, "failed": 0, "skipped": 0, "error": None}
    flagged: list[EmailIngestion] = []
    client = None
    # Imported invoices belong to the inbox's company, and the fraud check
    # compares them only with that company's invoices.
    previous_tenant = db.info.get("organization_id", _NO_TENANT)
    set_tenant(db, mailbox.organization_id)
    try:
        client = (connect_fn or connect)(mailbox.imap_host, mailbox.imap_port, mailbox.username,
                            decrypt_password(mailbox.password_encrypted))
        for uid in _new_uids(client, mailbox):
            message = _fetch(client, uid)
            if message is not None:
                summary["messages"] += 1
                message_id = str(message["Message-ID"] or f"uid:{mailbox.uid_validity}:{uid}")[:512]
                for name, content in _invoice_attachments(message):
                    seen = db.query(EmailIngestion.id).filter(
                        EmailIngestion.mailbox_id == mailbox.id,
                        EmailIngestion.message_id == message_id,
                        EmailIngestion.attachment_name == name[:512],
                    ).first()
                    if seen:
                        continue
                    record = _import_attachment(db, mailbox, message, message_id, name, content)
                    key = {"PROCESSED": "invoices", "FAILED": "failed", "SKIPPED": "skipped"}[record.status]
                    summary[key] += 1
                    if record.risk_level in ("HIGH", "CRITICAL"):
                        flagged.append(record)
            # Advance after each message, so a crash re-reads at most one.
            mailbox.last_uid = uid
            db.commit()
        mailbox.last_error = None
    except Exception as e:
        db.rollback()
        summary["error"] = mailbox.last_error = friendly_error(e)
    finally:
        mailbox.last_checked_at = datetime.now(timezone.utc)
        db.commit()
        if client is not None:
            try:
                client.logout()
            except Exception:
                pass
        lock.release()
        if previous_tenant is _NO_TENANT:
            clear_tenant(db)
        else:
            set_tenant(db, previous_tenant)

    if flagged:
        _send_alert_email(mailbox.owner.email if mailbox.owner else mailbox.email, flagged)
    return summary
