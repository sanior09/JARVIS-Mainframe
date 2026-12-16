# J.A.R.V.I.S. Mainframe Multi-Stage Dockerfile (Phase E — Section 19)
# Supports CPU development containers and NVIDIA CUDA Future 9U Server deployment.
# Note: Single-node container deployment is NOT full High-Availability without external redundancy.

FROM python:3.11-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    git \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install -r requirements.txt


FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    JARVIS_DEPLOYMENT_MODE="local_server" \
    JARVIS_SERVER_HOST="0.0.0.0" \
    JARVIS_SERVER_PORT="5050"

WORKDIR /app

RUN useradd --create-home --shell /bin/bash jarvis \
    && apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /opt/venv /opt/venv
COPY . /app

RUN mkdir -p /app/data /app/logs /app/system_cache /app/jarvis_vector_db \
    && chown -R jarvis:jarvis /app

USER jarvis
EXPOSE 5050

STOPSIGNAL SIGTERM

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
    CMD curl -fsS http://127.0.0.1:5050/ || exit 1

CMD ["python", "jarvis.py"]
