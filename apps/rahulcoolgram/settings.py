from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings come from environment variables (or a .env file)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Where we forward every customer message (our omnichannel API).
    omnichannel_webhook_url: str = "http://localhost:8000/webhooks/rahulcoolgram"
    # Signs every webhook, so the receiver knows it is really from us.
    rahulcoolgram_webhook_secret: str = Field(default="dev-webhook-secret", min_length=1)
    webhook_poll_seconds: float = 0.3
    # The store must send this in the X-RahulCoolGram-Key header.
    rahulcoolgram_api_key: str = Field(default="dev-secret", min_length=1)
    # RahulChat (like WhatsApp) and CoolPay (a wallet) live in this app too.
    rahulchat_webhook_url: str = "http://localhost:8000/webhooks/rahulchat"
    wallet_webhook_url: str = "http://localhost:8000/webhooks/wallet"
    wallet_api_key: str = Field(default="dev-wallet-key", min_length=1)
    wallet_webhook_secret: str = Field(default="dev-wallet-secret", min_length=1)
    public_url: str = "http://localhost:8100"  # start of checkout links
    database_path: str = "rahulcoolgram.db"


settings = Settings()
