"""
Background thread that checks every enabled inbox every MAIL_POLL_INTERVAL_SECONDS
(default 5 minutes). MAIL_POLLING=off disables it (tests do).

It runs inside the API process, so run one server process: with several
workers each would poll. A duplicate import is still prevented by the
per-message record, but the work would be done twice.
"""

import os
import threading

from app.database.connection import SessionLocal
from app.mail.ingest import MailboxBusy, sync_mailbox
from app.models.mailbox import MailboxConnection

POLL_INTERVAL_SECONDS = int(os.getenv("MAIL_POLL_INTERVAL_SECONDS", "300"))

_started = False
_start_lock = threading.Lock()
_stop = threading.Event()


def poll_once() -> None:
    with SessionLocal() as db:
        ids = [m.id for m in db.query(MailboxConnection.id).filter(MailboxConnection.enabled.is_(True))]
    # A fresh session per inbox: each one is limited to its own company.
    for mailbox_id in ids:
        with SessionLocal() as db:
            mailbox = db.get(MailboxConnection, mailbox_id)
            if mailbox is None or not mailbox.enabled:
                continue
            try:
                result = sync_mailbox(db, mailbox)
                if result["invoices"] or result["error"]:
                    print(f"[mail] {mailbox.email}: {result}")
            except MailboxBusy:
                pass
            except Exception as e:
                db.rollback()
                print(f"[mail] mailbox {mailbox_id}: {type(e).__name__}: {e}")


def _loop() -> None:
    while not _stop.wait(POLL_INTERVAL_SECONDS):
        try:
            poll_once()
        except Exception as e:
            print(f"[mail] poll failed: {type(e).__name__}: {e}")


def start_poller() -> None:
    """Start the polling thread once per process (idempotent)."""
    global _started
    if os.getenv("MAIL_POLLING", "on").lower() in ("off", "false", "0"):
        return
    with _start_lock:
        if _started:
            return
        _started = True
    threading.Thread(target=_loop, name="mail-poller", daemon=True).start()
    print(f"[mail] polling connected inboxes every {POLL_INTERVAL_SECONDS}s")
