from datetime import datetime
from sqlalchemy import Boolean, DateTime, Float, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from src.core.db import Base


class Snapshot(Base):
    __tablename__ = "snapshots"
    source_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    gmv: Mapped[float] = mapped_column(Float)
    ad_spend: Mapped[float] = mapped_column(Float)
    ad_gmv: Mapped[float | None] = mapped_column(Float, nullable=True)
    visitors: Mapped[int]
    orders: Mapped[int]
    roas: Mapped[float | None] = mapped_column(Float, nullable=True)
    conversion_rate: Mapped[float | None] = mapped_column(Float, nullable=True)


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), index=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    value: Mapped[float] = mapped_column(Float)
    threshold: Mapped[float] = mapped_column(Float)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    analysis_status: Mapped[str] = mapped_column(String(30), default="pending")
    analysis: Mapped[str | None] = mapped_column(Text, nullable=True)
