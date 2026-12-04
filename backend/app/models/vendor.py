from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.sql import func

from app.database.connection import Base


class Vendor(Base):
    __tablename__ = "vendors"
    # A GSTIN is unique within a company; two companies can share a supplier.
    __table_args__ = (UniqueConstraint("organization_id", "tax_id", name="uq_vendor_org_tax_id"),)

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(255), nullable=False, index=True)


    tax_id = Column(String(100), index=True, nullable=True)

    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True)

    email = Column(String(255), nullable=True)

    phone = Column(String(50), nullable=True)

    address = Column(String(500), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )
