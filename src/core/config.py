from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """集中管理配置；密钥通过环境变量传入。"""
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "sqlite:///./data/monitor.db"
    business_api_url: str = "http://127.0.0.1:8001"
    poll_interval: float = Field(default=5, ge=1)
    roas_target: float = Field(default=3.0, gt=0)
    conversion_target: float = Field(default=0.03, gt=0, le=1)
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4.1-mini"
    llm_api_key: SecretStr = SecretStr("")
