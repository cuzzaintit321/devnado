FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends git ca-certificates openssl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -m -u 10001 worker \
    && mkdir -p /data \
    && chown 10001:10001 /data \
    && chmod 0700 /data

WORKDIR /app
COPY worker.py status.py backup.py dashboard.py ./
RUN chmod 0755 /app && chmod 0644 /app/*.py

USER 10001:10001

HEALTHCHECK --interval=60s --timeout=10s --start-period=120s --retries=3 \
  CMD python -c "import os, pathlib, time; p = pathlib.Path(os.getenv('DB', '/data/jobs.db')).with_name('heartbeat'); assert p.is_file() and time.time() - p.stat().st_mtime < max(1800, int(os.getenv('INTERVAL', '3600')) + 1800)"

CMD ["python", "-u", "worker.py"]
