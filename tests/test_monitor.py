import asyncio
from datetime import datetime, timezone
import httpx
from fastapi.testclient import TestClient
from src.ai.service import AIService
from src.core.config import Settings
from src.core.db import Base, create_database
from src.main import app
from src.monitoring.collector import Collector
from src.monitoring.repository import MonitoringRepository
from src.monitoring.schemas import BusinessSnapshot
from src.monitoring.service import MonitoringService
from src.mock.main import app as mock_app


def snapshot(key, bad=False, zero=False):
    return BusinessSnapshot(source_id=key, observed_at=datetime.now(timezone.utc), gmv=3000 if bad else 10000, ad_gmv=2500 if bad else 9000, ad_spend=0 if zero else 2500, visitors=0 if zero else 1000, orders=0 if zero else (15 if bad else 50))


def db(tmp_path):
    settings = Settings(database_url=f"sqlite:///{tmp_path / 'test.db'}", llm_api_key="", poll_interval=1)
    engine, factory = create_database(settings.database_url)
    Base.metadata.create_all(engine)
    return settings, engine, factory


def test_rules(tmp_path):
    settings, engine, factory = db(tmp_path)
    with factory() as session:
        repo = MonitoringRepository(session)
        service = MonitoringService(repo, settings)
        assert service.ingest(snapshot('1'))[1] == []
        assert len(service.ingest(snapshot('2', True))[1]) == 2
        assert not service.ingest(snapshot('2', True))[1]
        assert not service.ingest(snapshot('3', True))[1]
        assert len(repo.alerts()) == 2
        metric, _ = service.ingest(snapshot('4', zero=True))
        assert metric.roas is None and metric.conversion_rate is None
        assert all(a.active for a in repo.alerts())
        service.ingest(snapshot('5'))
        assert not any(a.active for a in repo.alerts())
        assert len(service.ingest(snapshot('6', True))[1]) == 2
        assert len(repo.history()) == 6
    engine.dispose()


def test_collector_and_ai(tmp_path):
    settings, engine, factory = db(tmp_path)
    settings = settings.model_copy(update={'llm_api_key': __import__('pydantic').SecretStr('test-key')})
    calls = []
    def business_handler(request):
        if request.url.path == '/metrics':
            return httpx.Response(200, json=snapshot('a', True).model_dump(mode='json'))
        if request.url.path == '/daily-metrics':
            return httpx.Response(200, json=[])
        return httpx.Response(404)
    def ai_handler(request):
        assert request.url.path.endswith("/chat/completions")
        calls.append(request)
        assert request.headers['authorization'] == 'Bearer test-key'
        assert 'gmv' in request.content.decode()
        return httpx.Response(200, json={'choices':[{'message':{'content':'模拟模型响应：核查广告转化。'}}]})
    async def run():
        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(business_handler)) as client,
            httpx.AsyncClient(transport=httpx.MockTransport(ai_handler)) as ai_client,
        ):
            collector = Collector(client, factory, settings, ai_client=ai_client)
            await collector.collect_once()
            await asyncio.gather(*list(collector.tasks))
            await collector.collect_once()
            assert collector.status == 'online'
            assert len(calls) == 2
            with factory() as session:
                assert all(a.analysis_status == 'completed' for a in MonitoringRepository(session).alerts())
            metrics = collector.ingest(snapshot('b'))[0]
            disabled = AIService(client, Settings(llm_api_key=''))
            assert await disabled.analyze('roas', 3, metrics) == ('not_configured', None)
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(503))) as client:
            collector = Collector(client, factory, settings, ai_client=client)
            await collector.collect_once()
            assert collector.status == 'offline'
            assert (await collector.ai.analyze('roas', 3, metrics))[0] == 'failed'
    asyncio.run(run())
    engine.dispose()


def test_http_routes(tmp_path):
    with TestClient(mock_app) as client:
        assert client.put('/scenario/abnormal').status_code == 200
        result = client.get('/metrics').json()
        assert result['ad_gmv'] / result['ad_spend'] < 3
        assert client.put('/scenario/invalid').status_code == 400
        daily = client.get('/daily-metrics').json()
        assert len(daily) == 90 and len({r['day'] for r in daily}) == 30
        client.put('/scenario/auto')
    app.state.settings = Settings(database_url=f"sqlite:///{tmp_path / 'http.db'}", business_api_url='http://127.0.0.1:1', llm_api_key='')
    try:
        with TestClient(app) as client:
            assert client.get('/health').json() == {'status':'ok'}
            assert 'AI 电商经营监管中心' in client.get('/').text
            assert client.get('/api/dashboard').status_code == 200
            assert client.put('/api/demo/scenario/invalid').status_code == 400
    finally:
        del app.state.settings


def test_seed_and_daily_repository(tmp_path):
    from datetime import date
    import sqlite3
    from src.mock.seed import SEED_DB, prepare_runtime
    from src.monitoring.daily import DailyMetrics, DailyRepository
    path = tmp_path / 'business-runtime.db'
    prepare_runtime(path, date(2027, 1, 1))
    with sqlite3.connect(path) as conn:
        conn.row_factory = sqlite3.Row
        rows = [DailyMetrics.model_validate(dict(r)) for r in conn.execute('SELECT * FROM business_metrics')]
    assert SEED_DB.is_file() and len(rows) == 90
    assert max(row.day for row in rows) == date(2027, 1, 1)
    settings, engine, factory = db(tmp_path)
    with factory() as session:
        repo = DailyRepository(session)
        repo.save(rows)
        repo.save(rows)
        assert len(repo.history()) == 90
    engine.dispose()


def test_local_api_with_proxy(tmp_path, monkeypatch):
    """开启无效系统代理时，首次采集和场景切换仍能连接本机业务 API。"""
    import socket
    import threading
    import time
    import uvicorn

    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        monkeypatch.setenv(name, "http://127.0.0.1:1")
        monkeypatch.setenv(name.lower(), "http://127.0.0.1:1")
    monkeypatch.setenv("NO_PROXY", "")
    monkeypatch.setenv("no_proxy", "")

    # 使用动态端口，避免与正在运行的演示服务冲突。
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(mock_app, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started and time.monotonic() < deadline:
                time.sleep(0.05)
            assert server.started
            app.state.settings = Settings(
                database_url=f"sqlite:///{tmp_path / 'proxy.db'}",
                business_api_url=f"http://127.0.0.1:{port}",
                llm_api_key="",
            )
            with TestClient(app) as client:
                data = client.get("/api/dashboard").json()
                assert data["source_status"] == "online"
                assert data["latest"] is not None
                assert len(data["daily"]) == 90
                assert client.put("/api/demo/scenario/abnormal").json() == {"scenario": "abnormal"}
                assert client.put("/api/demo/scenario/normal").json() == {"scenario": "normal"}
                assert client.put("/api/demo/scenario/auto").status_code == 200
        finally:
            if hasattr(app.state, "settings"):
                del app.state.settings
            server.should_exit = True
            thread.join(timeout=10)
