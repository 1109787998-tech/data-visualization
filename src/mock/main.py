from datetime import datetime, timezone
from threading import Lock
from uuid import uuid4
from fastapi import FastAPI
from src.monitoring.schemas import BusinessSnapshot

app = FastAPI(title="模拟电商业务 API")
lock = Lock()
sequence = 0
scenario = "auto"


@app.put("/scenario/{mode}")
def change_scenario(mode: str):
    from fastapi import HTTPException
    global scenario
    if mode not in {"auto", "normal", "abnormal"}:
        raise HTTPException(400, "无效的演示场景")
    with lock:
        scenario = mode
    return {"scenario": mode}


@app.get("/metrics", response_model=BusinessSnapshot)
def get_metrics():
    """返回一个独立统计窗口。自动模式每六个窗口切换一次经营状态。"""
    global sequence
    with lock:
        sequence += 1
        n = sequence
        bad = scenario == "abnormal" or (scenario == "auto" and (n - 1) % 12 >= 6)
    visitors = 1000 + (n % 5) * 60
    orders = (15 if bad else 48) + n % 5
    return BusinessSnapshot(source_id=uuid4().hex, observed_at=datetime.now(timezone.utc),
        gmv=orders * 200, ad_spend=2500, visitors=visitors, orders=orders)
