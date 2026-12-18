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
    return BusinessSnapshot(source_id=key, observed_at=datetime.now(timezone.utc), gmv=3000 if bad else 10000, ad_spend=0 if zero else 2500, visitors=0 if zero else 1000, orders=0 if zero else (15 if bad else 50))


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
    def handler(request):
        if request.url.path == '/metrics':
            return httpx.Response(200, json=snapshot('a', True).model_dump(mode='json'))
        calls.append(request)
        assert request.headers['authorization'] == 'Bearer test-key'
        assert 'gmv' in request.content.decode()
        return httpx.Response(200, json={'choices':[{'message':{'content':'模拟模型响应：核查广告转化。'}}]})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            collector = Collector(client, factory, settings)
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
            collector = Collector(client, factory, settings)
            await collector.collect_once()
            assert collector.status == 'offline'
            assert (await collector.ai.analyze('roas', 3, metrics))[0] == 'failed'
    asyncio.run(run())
    engine.dispose()


def test_http_routes(tmp_path):
    with TestClient(mock_app) as client:
        assert client.put('/scenario/abnormal').status_code == 200
        result = client.get('/metrics').json()
        assert result['gmv'] / result['ad_spend'] < 3
        assert client.put('/scenario/invalid').status_code == 400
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
