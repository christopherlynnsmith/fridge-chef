# Fridge Chef — Google Cloud Run container image
FROM python:3.12-slim

# Install uv from official image
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PORT=8080

WORKDIR /app

# Install runtime dependencies first for better layer caching
COPY backend/pyproject.toml /app/backend/pyproject.toml
WORKDIR /app/backend
RUN uv sync --no-dev

# Copy application code and static frontend
COPY backend/main.py backend/models.py backend/prompts.py backend/recipe_service.py backend/storage.py backend/admin_auth.py /app/backend/
COPY frontend /app/frontend

# Run as non-root user
RUN useradd --create-home --shell /usr/sbin/nologin appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8080

# Cloud Run injects PORT (defaults to 8080)
CMD ["sh", "-c", "exec /app/backend/.venv/bin/uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers --forwarded-allow-ips='*'"]
