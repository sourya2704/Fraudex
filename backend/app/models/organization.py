from sqlalchemy import Boolean, Column, DateTime, Integer, String
from sqlalchemy.sql import func

from app.database.connection import Base


class Organization(Base):
    """A company using FrauDex. Its users only ever see its own data."""

    __tablename__ = "organizations"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    # The organization that runs this FrauDex deployment (holds the demo data).
    # Its admins manage what is shared by everyone: the fraud model.
    is_platform = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
