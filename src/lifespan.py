import asyncio
from contextlib import asynccontextmanager, suppress
import httpx
from fastapi import FastAPI
from sqlalchemy import update, inspect, text
from src.core.config import Settings
from src.core.db import Base, create_database
from src.monitoring.collector import Collector
from src.monitoring.models import Alert


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = getattr(app.state, "settings", None) or Settings()
    engine, session_factory = create_database(settings.database_url)
    Base.metadata.create_all(engine)
    # 兼容旧版数据库，保留已有记录。旧窗口缺少广告归因数据。
    if "ad_gmv" not in {c["name"] for c in inspect(engine).get_columns("snapshots")}:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE snapshots ADD COLUMN ad_gmv FLOAT"))
    # 上次进程中断的分析明确标记，避免一直显示处理中。
    with session_factory() as session:
        session.execute(update(Alert).where(Alert.analysis_status == "pending").values(analysis_status="interrupted"))
        session.commit()
    async with httpx.AsyncClient() as client:
        collector = Collector(client, session_factory, settings)
        app.state.collector = collector
        app.state.session_factory = session_factory
        await collector.collect_once()  # 首次采集完成后再提供网页和查询接口。
        task = asyncio.create_task(collector.run())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            await collector.close()
    engine.dispose()
