FROM python:3.12-slim
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends git ca-certificates openssl && rm -rf /var/lib/apt/lists/* && useradd -m -u 10001 worker && mkdir /data && chown worker /data
WORKDIR /app
COPY worker.py status.py backup.py dashboard.py ./
USER worker
CMD ["python","-u","worker.py"]
