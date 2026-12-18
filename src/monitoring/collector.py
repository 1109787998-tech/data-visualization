import asyncio
import logging
from datetime import datetime, timezone
import httpx
from src.ai.service import AIService
from src.core.config import Settings
from src.monitoring.repository import MonitoringRepository
from src.monitoring.schemas import BusinessSnapshot
from src.monitoring.service import MonitoringService
from src.monitoring.daily import DailyMetrics, DailyRepository


class Collector:
    """后台定时任务：采集 → 存储 → 规则 → AI。网页刷新独立运行。"""
    def __init__(self, client: httpx.AsyncClient, session_factory, settings: Settings, *, ai_client: httpx.AsyncClient):
        self.client = client
        self.session_factory = session_factory
        self.settings = settings
        self.ai = AIService(ai_client, settings)
        self.status = "waiting"
        self.last_success = None
        self.error = None
        self.tasks: set[asyncio.Task] = set()

    def ingest(self, data):
        # 同步 Session 在线程内创建、使用并关闭，避免阻塞异步 HTTP 事件循环。
        with self.session_factory() as session:
            service = MonitoringService(MonitoringRepository(session), self.settings)
            return service.ingest(data)

    def save_daily(self, rows: list[DailyMetrics]):
        with self.session_factory() as session:
            DailyRepository(session).save(rows)

    def save_analysis(self, alert_id, status, text):
        with self.session_factory() as session:
            MonitoringRepository(session).update_analysis(alert_id, status, text)

    async def analyze_alert(self, alert_id, code, threshold, metrics):
        status, text = await self.ai.analyze(code, threshold, metrics)
        await asyncio.to_thread(self.save_analysis, alert_id, status, text)

    def finish_task(self, task):
        self.tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            self.error = "异常分析结果保存失败"

    async def collect_once(self):
        try:
            response = await self.client.get(self.settings.business_api_url.rstrip("/") + "/metrics", timeout=8)
            response.raise_for_status()
            data = BusinessSnapshot.model_validate(response.json())
            daily_response = await self.client.get(self.settings.business_api_url.rstrip("/") + "/daily-metrics", timeout=8)
            daily_response.raise_for_status()
            daily = [DailyMetrics.model_validate(row) for row in daily_response.json()]
            await asyncio.to_thread(self.save_daily, daily)
            metrics, alerts = await asyncio.to_thread(self.ingest, data)
            self.status, self.error = "online", None
            self.last_success = datetime.now(timezone.utc)
            for alert_id, code, threshold in alerts:
                task = asyncio.create_task(self.analyze_alert(alert_id, code, threshold, metrics))
                self.tasks.add(task)
                task.add_done_callback(self.finish_task)
        except (httpx.HTTPError, ValueError) as exc:
            self.status, self.error = "offline", "业务 API 不可用或数据格式错误；显示最后成功采集的数据。"
            # 记录失败类型和 HTTP 状态码，不输出业务数据或密钥。
            status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else "-"
            logging.warning("业务 API 采集失败：%s（HTTP %s）", type(exc).__name__, status)
        except Exception:
            self.status, self.error = "offline", "数据处理失败，请检查数据库和服务日志。"
            logging.exception("采集任务失败")

    async def run(self):
        while True:
            await asyncio.sleep(self.settings.poll_interval)
            await self.collect_once()

    async def close(self):
        for task in list(self.tasks):
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
