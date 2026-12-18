FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim
WORKDIR /app
# /etc/mime.types, so FileResponse sends audio/flac etc. instead of text/plain
RUN apt-get update && apt-get install -y --no-install-recommends media-types && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend backend
COPY frontend frontend
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
