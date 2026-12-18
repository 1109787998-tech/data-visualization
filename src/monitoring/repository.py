from sqlalchemy import select
from sqlalchemy.orm import Session
from src.monitoring.models import Alert, Snapshot
from src.monitoring.schemas import AlertResponse, MetricResponse


class MonitoringRepository:
    """封装数据库操作；Session 由外部创建并传入。"""
    def __init__(self, session: Session):
        self.session = session

    def save_snapshot(self, data: MetricResponse) -> bool:
        if self.session.get(Snapshot, data.source_id) is not None:
            return False
        self.session.add(Snapshot(**data.model_dump()))
        return True

    def active_alert(self, code: str) -> Alert | None:
        return self.session.scalar(select(Alert).where(Alert.code == code, Alert.active.is_(True)))

    def create_alert(self, code: str, data: MetricResponse, value: float, threshold: float) -> Alert:
        alert = Alert(code=code, observed_at=data.observed_at, value=value, threshold=threshold)
        self.session.add(alert)
        self.session.flush()  # 获取数据库生成的 ID，统一由 Service 提交事务。
        return alert

    def update_analysis(self, alert_id: int, status: str, analysis: str | None):
        alert = self.session.get(Alert, alert_id)
        if alert is not None:
            alert.analysis_status = status
            alert.analysis = analysis
        self.session.commit()

    def history(self, limit: int = 60) -> list[MetricResponse]:
        rows = self.session.scalars(select(Snapshot).where(Snapshot.ad_gmv.is_not(None)).order_by(Snapshot.observed_at.desc()).limit(limit)).all()
        return [MetricResponse.model_validate(row, from_attributes=True) for row in reversed(rows)]

    def alerts(self, limit: int = 30) -> list[AlertResponse]:
        rows = self.session.scalars(select(Alert).order_by(Alert.active.desc(), Alert.id.desc()).limit(limit)).all()
        return [AlertResponse.model_validate(row, from_attributes=True) for row in rows]
