from datetime import datetime
from pydantic import BaseModel, Field, model_validator


class BusinessSnapshot(BaseModel):
    """业务系统返回的一个统计窗口（金额单位：元）。"""
    source_id: str
    observed_at: datetime
    gmv: float = Field(ge=0, allow_inf_nan=False)
    ad_spend: float = Field(ge=0, allow_inf_nan=False)
    visitors: int = Field(ge=0)
    orders: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_counts(self):
        if self.orders > self.visitors:
            raise ValueError("演示数据约定每名访客最多成交一次")
        return self


class MetricResponse(BusinessSnapshot):
    roas: float | None
    conversion_rate: float | None


class AlertResponse(BaseModel):
    id: int
    code: str
    observed_at: datetime
    value: float
    threshold: float
    active: bool
    analysis_status: str
    analysis: str | None = None


class DashboardResponse(BaseModel):
    latest: MetricResponse | None
    history: list[MetricResponse]
    alerts: list[AlertResponse]
    source_status: str
    last_success: datetime | None
    error: str | None
    roas_target: float
    conversion_target: float
    ai_enabled: bool
