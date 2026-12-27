FROM python:3.12-slim AS deps
COPY --from=ghcr.io/astral-sh/uv:0.13.14 /uv /bin/uv
ENV UV_PYTHON_DOWNLOADS=0 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

FROM python:3.12-slim
WORKDIR /app
COPY --from=deps /app/.venv .venv
COPY app app
COPY evaluation evaluation
ENV MODE=recorded
USER nobody
EXPOSE 8080
CMD [".venv/bin/uvicorn", "app.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080"]
