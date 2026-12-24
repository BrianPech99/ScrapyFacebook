FROM python:3.11-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    PLAYWRIGHT_BROWSERS_PATH=/opt/browsers DISPLAY=:99 TZ=America/Cancun
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
        libatomic1 xvfb x11vnc novnc websockify openbox x11-utils libgl1 tzdata && \
    rm -rf /var/lib/apt/lists/* && \
    useradd -m -u 10001 scanner && mkdir -p /app/data /profiles && \
    chown scanner:scanner /app/data /profiles
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install -r requirements.txt
RUN python -m playwright install-deps chromium && rm -rf /var/lib/apt/lists/*
RUN PLAYWRIGHT_DOWNLOAD_CONNECTION_TIMEOUT=120000 python -m playwright install --no-shell chromium
COPY src/ src/
COPY tests/ tests/
COPY docker/start.sh /usr/local/bin/start-panel
RUN sed -i 's/\r$//' /usr/local/bin/start-panel
USER scanner
CMD ["bash", "/usr/local/bin/start-panel"]
