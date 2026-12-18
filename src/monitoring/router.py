from fastapi import APIRouter, Request, HTTPException
from src.monitoring.repository import MonitoringRepository
from src.monitoring.schemas import DashboardResponse
from src.monitoring.daily import DailyRepository
import httpx

router = APIRouter(prefix="/api", tags=["经营监管"])


@router.get("/dashboard", response_model=DashboardResponse, summary="查询经营数据与异常事件")
def get_dashboard(request: Request):
    collector = request.app.state.collector
    with request.app.state.session_factory() as session:
        repository = MonitoringRepository(session)
        history = repository.history()
        alerts = repository.alerts()
        daily = DailyRepository(session).history()
    return DashboardResponse(latest=history[-1] if history else None, history=history,
        daily=daily, alerts=alerts, source_status=collector.status, last_success=collector.last_success,
        error=collector.error, roas_target=collector.settings.roas_target,
        conversion_target=collector.settings.conversion_target,
        ai_enabled=bool(collector.settings.llm_api_key.get_secret_value()))


@router.put("/demo/scenario/{mode}", summary="切换模拟经营场景")
async def change_scenario(mode: str, request: Request):
    if mode not in {"auto", "normal", "abnormal"}:
        raise HTTPException(400, "无效场景")
    collector = request.app.state.collector
    try:
        response = await collector.client.put(collector.settings.business_api_url.rstrip("/") + f"/scenario/{mode}", timeout=5)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError as exc:
        raise HTTPException(502, "模拟业务 API 不可用") from exc
