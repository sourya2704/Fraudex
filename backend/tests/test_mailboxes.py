"""Email intake: a fake IMAP server delivers real sample invoice PDFs."""

import imaplib
import os
from email.message import EmailMessage

from fastapi.testclient import TestClient

from app.core.security import create_access_token, hash_password
from app.mail import ingest
from app.mail.crypto import decrypt_password, encrypt_password
from app.main import app
from app.models.fraud_detection_result import FraudDetectionResult
from app.models.invoice import Invoice
from app.models.mailbox import EmailIngestion, MailboxConnection
from app.models.notification import Notification
from app.models.user import User

SAMPLES = os.path.join(os.path.dirname(__file__), "..", "..", "sample_invoices")


def _pdf(name):
    with open(os.path.join(SAMPLES, name), "rb") as f:
        return f.read()


def _message(msg_id, attachments=(), subject="Invoice"):
    m = EmailMessage()
    m["From"] = "Billing <billing@vendor.example>"
    m["To"] = "accounts@company.example"
    m["Subject"] = subject
    m["Message-ID"] = msg_id
    m["Date"] = "Mon, 23 Nov 2026 10:00:00 +0530"
    m.set_content("Please find the invoice attached.")
    for filename, data, ctype in attachments:
        main, sub = ctype.split("/")
        m.add_attachment(data, maintype=main, subtype=sub, filename=filename)
    return m.as_bytes()


class FakeImap:
    """The imaplib calls ingest makes, over an in-memory folder."""

    def __init__(self, messages, validity=b"7"):
        self.messages = dict(messages)  # uid -> raw bytes
        self.validity = validity
        self.logged_out = False

    def select(self, folder, readonly=False):
        return "OK", [str(len(self.messages)).encode()]

    def response(self, code):
        return code, [self.validity]

    def uid(self, command, *args):
        if command == "SEARCH":
            if args[1] == "SINCE":
                uids = sorted(self.messages)
            else:
                start = int(args[2].split(":")[0])
                uids = [u for u in sorted(self.messages) if u >= start] or sorted(self.messages)[-1:]
            return "OK", [" ".join(map(str, uids)).encode()]
        uid = int(args[0])
        raw = self.messages[uid]
        return "OK", [(f"1 (UID {uid} BODY[] {{{len(raw)}}}".encode(), raw), b")"]

    def logout(self):
        self.logged_out = True


def _setup(db, role="FINANCE_MANAGER"):
    user = User(name="Owner", email="owner@company.example", password_hash=hash_password("pw123456"), role=role)
    db.add(user)
    db.commit()
    mailbox = MailboxConnection(user_id=user.id, email="accounts@company.example", imap_host="imap.gmail.com",
                                imap_port=993, username="accounts@company.example",
                                password_encrypted=encrypt_password("app-password"), folder="INBOX")
    db.add(mailbox)
    db.commit()
    return user, mailbox


def test_password_is_encrypted_and_round_trips():
    token = encrypt_password("abcd efgh ijkl mnop")
    assert "abcd" not in token
    assert decrypt_password(token) == "abcd efgh ijkl mnop"


def test_known_providers():
    assert ingest.imap_host_for("x@gmail.com") == "imap.gmail.com"
    assert ingest.imap_host_for("x@outlook.com") == "outlook.office365.com"
    assert ingest.imap_host_for("x@mycompany.in") is None


def test_sync_imports_checks_and_notifies(db):
    user, mailbox = _setup(db)
    fake = FakeImap({
        1: _message("<a@v>", [("invoice_1_normal.pdf", _pdf("invoice_1_normal.pdf"), "application/pdf")]),
        2: _message("<b@v>"),  # no attachment
        3: _message("<c@v>", [("notes.txt", b"hello", "text/plain")]),  # not an invoice file
    })
    seen_password = []

    def connect(host, port, username, password):
        seen_password.append(password)
        return fake

    result = ingest.sync_mailbox(db, mailbox, connect_fn=connect)

    assert seen_password == ["app-password"]
    assert result == {"messages": 3, "invoices": 1, "failed": 0, "skipped": 0, "error": None}
    assert fake.logged_out
    db.refresh(mailbox)
    assert (mailbox.last_uid, mailbox.uid_validity, mailbox.invoices_imported) == (3, "7", 1)
    assert mailbox.last_error is None and mailbox.last_checked_at is not None

    record = db.query(EmailIngestion).one()
    assert record.status == "PROCESSED" and record.attachment_name == "invoice_1_normal.pdf"
    invoice = db.get(Invoice, record.invoice_id)
    assert invoice.uploaded_by == user.id
    assert invoice.invoice_number == "INV-2024-001"
    assert str(invoice.total_amount) == "11800.00"
    assert db.query(FraudDetectionResult).filter_by(invoice_id=invoice.id).one().risk_level == record.risk_level

    note = db.query(Notification).filter_by(user_id=user.id, type="INVOICE_FROM_EMAIL").one()
    assert "billing@vendor.example" in note.message and note.invoice_id == invoice.id


def test_only_new_messages_and_no_duplicates(db):
    _, mailbox = _setup(db)
    pdf = _pdf("invoice_1_normal.pdf")
    fake = FakeImap({1: _message("<a@v>", [("inv.pdf", pdf, "application/pdf")])})
    ingest.sync_mailbox(db, mailbox, connect_fn=lambda *a: fake)

    # Nothing new: the IMAP "2:*" search returns the last message again; it is ignored.
    assert ingest.sync_mailbox(db, mailbox, connect_fn=lambda *a: fake)["messages"] == 0

    # A new message, and the first one delivered again under a new UID.
    fake.messages[2] = _message("<d@v>", [("second.pdf", _pdf("invoice_3_invalid_tax.pdf"), "application/octet-stream")])
    fake.messages[3] = fake.messages[1]
    result = ingest.sync_mailbox(db, mailbox, connect_fn=lambda *a: fake)
    assert result["messages"] == 2 and result["invoices"] == 1
    assert db.query(EmailIngestion).count() == 2
    assert db.query(Invoice).count() == 2


def test_new_uidvalidity_restarts_from_lookback(db):
    _, mailbox = _setup(db)
    fake = FakeImap({1: _message("<a@v>")})
    ingest.sync_mailbox(db, mailbox, connect_fn=lambda *a: fake)
    fake.validity = b"8"
    fake.messages = {1: _message("<z@v>", [("x.pdf", _pdf("invoice_1_normal.pdf"), "application/pdf")])}
    assert ingest.sync_mailbox(db, mailbox, connect_fn=lambda *a: fake)["invoices"] == 1


def test_login_failure_is_stored_not_raised(db):
    _, mailbox = _setup(db)

    def bad_login(*args):
        raise imaplib.IMAP4.error("[AUTHENTICATIONFAILED] Invalid credentials")

    result = ingest.sync_mailbox(db, mailbox, connect_fn=bad_login)
    assert result["error"].startswith("Login failed")
    db.refresh(mailbox)
    assert mailbox.last_error.startswith("Login failed") and mailbox.last_uid is None


def test_api_connect_list_activity_and_permissions(db, monkeypatch):
    owner = User(name="Fin", email="fin@company.example", password_hash=hash_password("pw123456"), role="FINANCE_MANAGER")
    staff = User(name="Emp", email="emp@company.example", password_hash=hash_password("pw123456"), role="EMPLOYEE")
    db.add_all([owner, staff])
    db.commit()
    client = TestClient(app)
    h = {"Authorization": f"Bearer {create_access_token({'sub': str(owner.id), 'role': owner.role})}"}

    logins = []
    fake = FakeImap({1: _message("<a@v>", [("inv.pdf", _pdf("invoice_1_normal.pdf"), "application/pdf")])})

    def connect(host, port, username, password):
        logins.append((host, port, username, password))
        if password != "abcdefghijklmnop":
            raise imaplib.IMAP4.error("AUTHENTICATIONFAILED")
        return fake

    monkeypatch.setattr(ingest, "connect", connect)

    bad = client.post("/mailboxes/", json={"email": "acc@gmail.com", "password": "wrong"}, headers=h)
    assert bad.status_code == 400 and "App Password" in bad.json()["detail"]

    # Gmail shows app passwords in groups of four; the spaces are dropped.
    r = client.post("/mailboxes/", json={"email": "Acc@Gmail.com", "password": "abcd efgh ijkl mnop"}, headers=h)
    assert r.status_code == 201, r.text
    box = r.json()
    assert box["email"] == "acc@gmail.com" and box["imap_host"] == "imap.gmail.com"
    assert "password" not in str(box).lower()
    assert logins[-1] == ("imap.gmail.com", 993, "acc@gmail.com", "abcdefghijklmnop")

    assert client.post("/mailboxes/", json={"email": "acc@gmail.com", "password": "abcdefghijklmnop"},
                       headers=h).status_code == 409
    assert client.post("/mailboxes/", json={"email": "a@mycompany.in", "password": "x"},
                       headers=h).status_code == 400

    sync = client.post(f"/mailboxes/{box['id']}/sync", headers=h).json()
    assert sync["result"]["invoices"] == 1 and sync["mailbox"]["invoices_imported"] == 1
    activity = client.get(f"/mailboxes/{box['id']}/activity", headers=h).json()
    assert activity[0]["status"] == "PROCESSED" and activity[0]["invoice_id"]

    assert client.patch(f"/mailboxes/{box['id']}", json={"enabled": False}, headers=h).json()["enabled"] is False
    assert [b["id"] for b in client.get("/mailboxes/", headers=h).json()] == [box["id"]]

    hs = {"Authorization": f"Bearer {create_access_token({'sub': str(staff.id), 'role': staff.role})}"}
    assert client.get("/mailboxes/", headers=hs).status_code == 403

    assert client.delete(f"/mailboxes/{box['id']}", headers=h).status_code == 204
    assert db.query(Invoice).count() == 1  # imported invoices are kept
