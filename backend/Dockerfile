# syntax=docker/dockerfile:1
FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/backend STUDY_DATA_DIR=/app/.data
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-chi-sim \
    && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt backend/requirements.txt
RUN --mount=type=secret,id=build_ca \
    if test -s /run/secrets/build_ca; then export PIP_CERT=/run/secrets/build_ca; fi; \
    python -m pip install --disable-pip-version-check --no-cache-dir --upgrade "pip>=26.2,<27" && \
    python -m pip install --disable-pip-version-check --no-cache-dir -r backend/requirements.txt
COPY --chown=10001:10001 backend/study backend/study
COPY --chown=10001:10001 backend/migrations backend/migrations
RUN useradd --system --uid 10001 workspace && mkdir -p /app/.data && chown workspace /app/.data
USER workspace
EXPOSE 7861
CMD ["python", "-m", "uvicorn", "study.api:app", "--host", "0.0.0.0", "--port", "7861"]
