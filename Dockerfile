# syntax=docker/dockerfile:1
FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src/ src/
RUN uv sync --frozen --no-dev

FROM python:3.12-slim
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --system --uid 1000 --home-dir /app --shell /usr/sbin/nologin aurora \
 && mkdir -p /app/var && chown aurora:aurora /app/var
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY --from=build /app/src /app/src
COPY dados/ /app/dados/
RUN chmod -R a-w /app/dados \
 && chown -R aurora:aurora /app/.venv/lib/python3.12/site-packages/google/adk/cli/browser/assets/config
ENV PATH=/app/.venv/bin:$PATH \
    AURORA_HOST=0.0.0.0 \
    CONDOMINIUM_DB=/app/var/condominium.db \
    SESSIONS_DB=/app/var/sessions.db \
    PYTHONUNBUFFERED=1
VOLUME /app/var
EXPOSE 8000
USER aurora
CMD ["aurora-api"]
