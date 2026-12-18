"""每日经营数据的校验、存储和查询，与实时窗口分开。"""
from datetime import date
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import Date, String, select
from sqlalchemy.orm import Mapped, mapped_column, Session
from src.core.db import Base


class DailyMetrics(BaseModel):
    day: date
    platform: str
    gmv: int = Field(ge=0)
    ad_spend: int = Field(ge=0)
    ad_gmv: int = Field(ge=0)
    visitors: int = Field(ge=0)
    orders: int = Field(ge=0)
    refund_amount: int = Field(ge=0)

    @model_validator(mode='after')
    def validate_totals(self):
        if self.ad_gmv > self.gmv or self.refund_amount > self.gmv or self.orders > self.visitors:
            raise ValueError('经营数据不符合演示口径')
        return self


class DailySnapshot(Base):
    __tablename__ = 'daily_snapshots'
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    platform: Mapped[str] = mapped_column(String(30), primary_key=True)
    gmv: Mapped[int]
    ad_spend: Mapped[int]
    ad_gmv: Mapped[int]
    visitors: Mapped[int]
    orders: Mapped[int]
    refund_amount: Mapped[int]


class DailyRepository:
    def __init__(self, session: Session):
        self.session = session

    def save(self, rows: list[DailyMetrics]):
        # 日期+平台唯一；重复采集更新原记录，避免累计值被重复相加。
        for row in rows:
            self.session.merge(DailySnapshot(**row.model_dump()))
        self.session.commit()

    def history(self) -> list[DailyMetrics]:
        rows = self.session.scalars(select(DailySnapshot).order_by(DailySnapshot.day.desc(), DailySnapshot.platform).limit(90)).all()
        return [DailyMetrics.model_validate(row, from_attributes=True) for row in rows]
