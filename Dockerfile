FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim
WORKDIR /app
# /etc/mime.types, so FileResponse sends audio/flac etc. instead of text/plain
RUN apt-get update && apt-get install -y --no-install-recommends media-types && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend backend
COPY frontend frontend
# uid 1000 = the admin user that owns the bind mounts on the host; only these two dirs are writable
RUN mkdir -p /data frontend/assets/covers && chown 1000:1000 /data frontend/assets/covers
USER 1000:1000
ENV PATH="/app/.venv/bin:$PATH"
# the root filesystem is read-only, yt-dlp keeps its cache here
ENV XDG_CACHE_HOME=/tmp
EXPOSE 8000
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
