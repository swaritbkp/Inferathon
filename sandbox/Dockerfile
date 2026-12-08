# Surya Desk sandbox (Cloud Run). Build from the repo root:
#   docker build -f sandbox/Dockerfile -t surya-sandbox .
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.5 /uv /usr/local/bin/uv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv PATH="/opt/venv/bin:$PATH" SIE_MODE=replay PORT=8080

WORKDIR /app
# Dependencies first (cached layer), then only what the pipeline reads at runtime (never .env).
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --extra sandbox --no-install-project
COPY src ./src
COPY sandbox ./sandbox
COPY config ./config
COPY rules ./rules
COPY schemas ./schemas
COPY data ./data
COPY docs/eval-live.json ./docs/eval-live.json
COPY tests/fixtures ./tests/fixtures
RUN uv sync --frozen --no-dev --extra sandbox \
    && useradd --create-home --uid 10001 app && chown -R app /app
USER app

EXPOSE 8080
CMD ["sh", "-c", "uvicorn sandbox.app:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1"]
