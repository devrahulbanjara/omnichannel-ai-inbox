# RahulCoolGram, RahulChat and the CoolPay wallet in one small app.
FROM ghcr.io/astral-sh/uv:0.13-python3.14-trixie-slim

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_DEV=1 PATH="/app/.venv/bin:$PATH"

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project
COPY . .

RUN useradd --system app && mkdir /data && chown app /data
ENV DATABASE_PATH=/data/rahulcoolgram.db
USER app
EXPOSE 8100
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8100"]
