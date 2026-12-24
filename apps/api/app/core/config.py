from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LOCAL_ENVIRONMENTS = ("dev", "test")


class Settings(BaseSettings):
    app_name: str = "Omnichannel AI Inbox API"
    environment: str = "dev"  # dev, test or production
    metrics_token: SecretStr = SecretStr("")  # needed to read /health/metrics; empty: closed
    log_level: str = "INFO"
    log_json: bool = False  # one JSON object per log line
    database_url: str = "postgresql+psycopg://inbox:inbox@localhost:5432/inbox"
    public_url: str = "http://localhost:8000"  # this API as customers reach it, for pictures
    secure_cookies: bool = False  # True behind HTTPS
    cors_origins: list[str] = ["http://localhost:3000"]  # browser origins allowed to call the API
    rahulcoolgram_url: str = "http://localhost:8100"
    # Empty secrets are refused: anyone could sign with them.
    # Sent with every message to RahulCoolGram.
    rahulcoolgram_api_key: str = Field(default="dev-secret", min_length=1)
    # Signs the webhooks it sends us.
    rahulcoolgram_webhook_secret: str = Field(default="dev-webhook-secret", min_length=1)

    wallet_url: str = "http://localhost:8100"  # FoneDey runs inside the RahulCoolGram app
    wallet_api_key: str = Field(default="dev-wallet-key", min_length=1)
    wallet_webhook_secret: str = Field(default="dev-wallet-secret", min_length=1)

    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_api_key: SecretStr = SecretStr("")
    groq_model: str = ""
    # Answers simple messages, and the others when the main model fails. Has its own quota.
    groq_simple_model: str = "openai/gpt-oss-20b"
    groq_simple_effort: str = "low"  # how long the model thinks: low, medium or high
    groq_complex_effort: str = "medium"

    llm_timeout_seconds: float = 20  # per attempt
    llm_max_retries: int = 2  # after the first attempt, per model
    agent_turn_seconds: float = 75  # one whole reply, over all models and retries
    agent_wait_seconds: float = 3  # a customer may send one thought in several messages
    agent_messages_per_minute: int = Field(default=10, ge=1)  # per conversation

    # The AI run log: requests and responses of every model call, like Bedrock's.
    ai_log_content: bool = True  # False keeps only tokens, times and errors
    ai_log_days: int = 30  # older content is deleted

    worker_concurrency: int = 10  # jobs at the same time in one worker

    # Langfuse: traces of every model call. Keys from the project's settings page.
    langfuse_public_key: str = ""
    langfuse_secret_key: SecretStr = SecretStr("")
    langfuse_base_url: str = "https://cloud.langfuse.com"
    langfuse_tracing_enabled: bool = True  # also off when the keys are empty

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode="after")
    def refuse_development_values_outside_dev(self) -> Settings:
        if self.environment in LOCAL_ENVIRONMENTS:
            return self
        for name in (
            "rahulcoolgram_api_key",
            "rahulcoolgram_webhook_secret",
            "wallet_api_key",
            "wallet_webhook_secret",
        ):
            if getattr(self, name).startswith("dev-"):
                raise ValueError(f"{name.upper()} still has its development value")
        if not self.secure_cookies:
            raise ValueError("SECURE_COOKIES must be true")
        return self

    @property
    def postgres_url(self) -> str:
        """The database address without the SQLAlchemy driver name."""
        return self.database_url.replace("postgresql+psycopg://", "postgresql://", 1)


settings = Settings()
