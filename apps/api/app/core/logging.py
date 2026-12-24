import sys
from contextvars import ContextVar

from loguru import logger

# Travels from the HTTP request into its jobs, so one id finds every log line.
current_request_id: ContextVar[str] = ContextVar("current_request_id", default="-")

FORMAT = (
    "<green>{time:HH:mm:ss.SSS}</green> | <level>{level: <7}</level> | "
    "<cyan>{extra[request_id]}</cyan> | {message}"
)


def configure_logging(level: str, json: bool) -> None:
    """Plain-text log lines, or one JSON object per line when `json` is true."""
    logger.remove()
    logger.configure(extra={"request_id": "-"})  # outside a request
    logger.add(sys.stdout, level=level, format=FORMAT, serialize=json)
