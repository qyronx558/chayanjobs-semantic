FROM ghcr.io/astral-sh/uv:0.9-python3.12-bookworm-slim

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy MODEL_DIR=/app/models

COPY pyproject.toml uv.lock LICENSE ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev
RUN uv run --no-sync python -c "from pathlib import Path; from chayan_semantic.services.embedder import download_model; download_model(Path('models'))"

RUN useradd --create-home app
USER app
EXPOSE 8100
CMD ["/bin/sh", "-c", "exec /app/.venv/bin/chayan-semantic serve --host 0.0.0.0 --port ${PORT:-8100}"]
