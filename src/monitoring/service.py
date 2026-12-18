from src.core.config import Settings
from src.monitoring.repository import MonitoringRepository
from src.monitoring.schemas import BusinessSnapshot, MetricResponse


class MonitoringService:
    """计算经营指标、判定异常，并在同一事务保存业务数据和预警。"""
    def __init__(self, repository: MonitoringRepository, settings: Settings):
        self.repository = repository
        self.settings = settings

    def ingest(self, data: BusinessSnapshot) -> tuple[MetricResponse, list[tuple[int, str, float]]]:
        metrics = MetricResponse(**data.model_dump(),
            roas=round(data.ad_gmv / data.ad_spend, 4) if data.ad_spend and data.ad_gmv is not None else None,
            conversion_rate=round(data.orders / data.visitors, 6) if data.visitors else None)
        new_alerts = []
        if not self.repository.save_snapshot(metrics):
            return metrics, new_alerts
        for code, value, threshold in [
            ("roas", metrics.roas, self.settings.roas_target),
            ("conversion_rate", metrics.conversion_rate, self.settings.conversion_target),
        ]:
            current = self.repository.active_alert(code)
            if value is None:
                continue  # 无有效分母时保持原状态，避免误报恢复。
            if value < threshold and current is None:
                alert = self.repository.create_alert(code, metrics, value, threshold)
                new_alerts.append((alert.id, code, threshold))
            elif value >= threshold and current is not None:
                current.active = False
        self.repository.session.commit()
        return metrics, new_alerts
