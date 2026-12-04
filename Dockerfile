# Pinned base image by exact version. For full byte-reproducibility, also pin the digest:
# FROM python:3.11.18-slim-bookworm@sha256:<digest>
FROM python:3.11.18-slim-bookworm

WORKDIR /app

# Install pinned uv, then install ONLY the locked dependencies (no project, no dev).
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv==0.13.12 \
    && uv sync --frozen --no-dev --no-install-project

# Application code and config (data/sample is the small seeded example).
COPY src ./src
COPY config ./config
COPY data ./data

# src/ layout: make the package importable without an install step.
ENV PYTHONPATH=/app/src
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

ENTRYPOINT ["python", "-m", "pm.cli"]