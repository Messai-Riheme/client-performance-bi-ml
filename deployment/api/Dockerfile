# Prediction API (Flask + scikit-learn) served by gunicorn.
# Build context: repository root (see docker-compose.yml).
FROM python:3.12-slim AS base

# The package is installed into site-packages, so data/model paths cannot be
# derived from its location: they are pinned to the image layout below.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    CLIENTPERF_RAW_DIR=/app/data/sample \
    CLIENTPERF_PROCESSED_DIR=/app/data/processed \
    CLIENTPERF_MODELS_DIR=/app/models \
    CLIENTPERF_REPORTS_DIR=/app/reports \
    MODEL_PATH=/app/models/client_performance.joblib

WORKDIR /app

COPY requirements.txt pyproject.toml README.md ./
RUN pip install -r requirements.txt gunicorn==23.0.0

COPY src ./src
COPY sql ./sql
COPY data/sample ./data/sample
RUN pip install --no-deps . \
    # Train the model at build time on the synthetic sample so the image is
    # self-contained and reproducible (same data + seed => same model).
    && python -m clientperf.ml.train --model-out "$MODEL_PATH" --metrics-out /app/reports/metrics.json --n-repeats 3

RUN useradd --create-home --uid 10001 appuser && chown -R appuser /app
USER appuser

EXPOSE 5000
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:5000/health', timeout=2).status == 200 else 1)"

CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "--access-logfile", "-", "clientperf.api.app:create_app()"]
