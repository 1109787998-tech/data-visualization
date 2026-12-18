import httpx
from src.core.config import Settings
from src.monitoring.schemas import MetricResponse


class AIService:
    """组织业务上下文，通过兼容 Chat Completions 的 HTTP API 请求模型。"""
    def __init__(self, client: httpx.AsyncClient, settings: Settings):
        self.client = client
        self.settings = settings

    async def analyze(self, code: str, threshold: float, data: MetricResponse) -> tuple[str, str | None]:
        key = self.settings.llm_api_key.get_secret_value()
        if not key:
            return "not_configured", None
        prompt = f"异常指标: {code}；目标下限: {threshold}；业务数据: {data.model_dump_json()}"
        try:
            response = await self.client.post(
                self.settings.llm_base_url.rstrip("/") + "/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json={"model": self.settings.llm_model, "messages": [
                    {"role": "system", "content": "你是电商经营分析助手。使用中文，按异常事实、待核实的可能原因、处理建议三段输出，150字以内。ROAS是广告归因成交额/广告消耗，并非利润。原因只能作为假设，禁止编造数据或确认未经核实的因果。"},
                    {"role": "user", "content": prompt}], "temperature": 0.2},
                timeout=25,
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            if not isinstance(content, str) or not content.strip():
                raise ValueError("空模型响应")
            return "completed", content.strip()
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
            return "failed", "模型调用失败，请检查模型配置与网络。"
