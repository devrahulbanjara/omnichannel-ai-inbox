import langfuse.openai  # noqa: F401  patches openai so every call is traced
from langfuse import Langfuse

from app.core.config import settings
from app.core.privacy import hide_in


def hide_data(*, data, **_kwargs):
    """Langfuse calls this before anything leaves our server."""
    return hide_in(data)


# The patched openai client sends its traces through this client.
tracing = Langfuse(
    public_key=settings.langfuse_public_key,
    secret_key=settings.langfuse_secret_key.get_secret_value(),
    base_url=settings.langfuse_base_url,
    tracing_enabled=settings.langfuse_tracing_enabled and bool(settings.langfuse_public_key),
    environment=settings.environment,
    mask=hide_data,
)
