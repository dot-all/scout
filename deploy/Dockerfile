# Build from the repository root: docker build -f deploy/Dockerfile -t scout-engine .
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    SCOUT_DB_PATH=/data/scout.db

COPY apps/engine /tmp/engine
RUN pip install /tmp/engine && rm -rf /tmp/engine

RUN useradd --system --uid 10001 --home-dir /data --shell /usr/sbin/nologin scout \
    && mkdir /data \
    && chown scout:scout /data

USER scout
WORKDIR /data
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s \
    CMD python -c "import urllib.request as r; r.urlopen('http://127.0.0.1:8000/health', timeout=3)"

CMD ["scout", "serve", "--team", "--host", "0.0.0.0", "--port", "8000"]
