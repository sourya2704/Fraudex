from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.connection import Base


class MailboxConnection(Base):
    """An inbox FrauDex reads invoices from (IMAP, e.g. Gmail with an app password)."""

    __tablename__ = "mailbox_connections"
    __table_args__ = (UniqueConstraint("user_id", "email", name="uq_mailbox_user_email"),)

    id = Column(Integer, primary_key=True, index=True)
    # The owner: invoices from this inbox are uploaded in their name and they
    # get the notifications.
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True)

    email = Column(String(255), nullable=False)
    imap_host = Column(String(255), nullable=False)
    imap_port = Column(Integer, nullable=False, default=993)
    username = Column(String(255), nullable=False)
    password_encrypted = Column(Text, nullable=False)   # Fernet; never returned by the API
    folder = Column(String(255), nullable=False, default="INBOX")

    enabled = Column(Boolean, nullable=False, default=True)
    # IMAP position: messages with a UID above last_uid are new. UIDs only
    # mean something within one UIDVALIDITY, so a change resets last_uid.
    uid_validity = Column(String(50), nullable=True)
    last_uid = Column(Integer, nullable=True)

    last_checked_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(Text, nullable=True)
    invoices_imported = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    owner = relationship("User")


class EmailIngestion(Base):
    """One invoice attachment found in a connected inbox, and what happened to it."""

    __tablename__ = "email_ingestions"

    id = Column(Integer, primary_key=True, index=True)
    mailbox_id = Column(Integer, ForeignKey("mailbox_connections.id", ondelete="CASCADE"),
                        nullable=False, index=True)
    invoice_id = Column(Integer, ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True, index=True)

    message_id = Column(String(512), nullable=False, index=True)
    sender = Column(String(512), nullable=True)
    subject = Column(String(1000), nullable=True)
    received_at = Column(DateTime(timezone=True), nullable=True)
    attachment_name = Column(String(512), nullable=True)

    # PROCESSING while being imported, then PROCESSED, FAILED (could not read
    # the document) or SKIPPED (empty or too large)
    status = Column(String(20), nullable=False)
    risk_level = Column(String(20), nullable=True)
    risk_score = Column(Float, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
