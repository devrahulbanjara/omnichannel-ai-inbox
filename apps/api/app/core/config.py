from typing import Self

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_RAHULCOOLGRAM_KEY = "dev-secret"
LOCAL_ENVIRONMENTS = ("dev", "test")


class Settings(BaseSettings):
    app_name: str = "Omnichannel AI Inbox API"
    environment: str = "dev"
    log_level: str = "INFO"
    log_json: bool = False  # one JSON object per log line
    database_url: str = "postgresql+asyncpg://inbox:inbox@localhost:5432/inbox"
    cors_origins: list[str] = ["http://localhost:3000"]  # browser origins allowed to call the API
    rahulcoolgram_url: str = "http://localhost:8100"
    # Shared key, sent as X-RahulCoolGram-Key both ways.
    rahulcoolgram_api_key: str = DEV_RAHULCOOLGRAM_KEY

    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_api_key: SecretStr = SecretStr("")
    groq_model: str = ""
    groq_timeout_seconds: float = 20  # per attempt
    groq_max_retries: int = 2  # after the first attempt

    # Langfuse: traces of every model call. Keys from the project's settings page.
    langfuse_public_key: str = ""
    langfuse_secret_key: SecretStr = SecretStr("")
    langfuse_base_url: str = "https://cloud.langfuse.com"
    langfuse_tracing_enabled: bool = True  # also off when the keys are empty

    model_config = SettingsConfigDict(env_file=".env")

    @model_validator(mode="after")
    def check_rahulcoolgram_key(self) -> Self:
        # An empty key would match an empty or missing header and let any caller in.
        if not self.rahulcoolgram_api_key:
            raise ValueError("RAHULCOOLGRAM_API_KEY must not be empty")
        is_local = self.environment in LOCAL_ENVIRONMENTS
        if not is_local and self.rahulcoolgram_api_key == DEV_RAHULCOOLGRAM_KEY:
            raise ValueError(
                f"RAHULCOOLGRAM_API_KEY is the public development key; set a secret one "
                f"when ENVIRONMENT is {self.environment!r}"
            )
        return self


settings = Settings()
