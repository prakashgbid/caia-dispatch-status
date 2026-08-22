# syntax=docker/dockerfile:1.7
FROM python:3.12-slim AS runtime
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN adduser --disabled-password --gecos "" app
COPY pyproject.toml ./
RUN pip install --no-cache-dir . && rm -rf /root/.cache
COPY app ./app
COPY migrations ./migrations
COPY deploy/entrypoint.sh ./entrypoint.sh
RUN chmod +x ./entrypoint.sh && chown -R app:app /srv
USER app
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s CMD \
  python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/health').status==200 else 1)"
ENTRYPOINT ["./entrypoint.sh"]
