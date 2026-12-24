FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FARM_HOST=0.0.0.0 \
    FARM_PORT=8080 \
    FARM_DATA_FILE=/app/var/network.json \
    FARM_ALLOW_REMOTE=1

WORKDIR /app
COPY --chown=10001:10001 . /app
RUN mkdir -p /app/var && chown -R 10001:10001 /app
USER 10001:10001

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=4s --start-period=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/health', timeout=3).read()" || exit 1

CMD ["python", "main.py", "serve", "--host", "0.0.0.0", "--port", "8080"]
