# Twiggy Genie Backend — Production Dockerfile (Render / Cloud Run)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DATASET_DIR=/app/dataset/twiggy_genie_v1

WORKDIR /app

# Install Python dependencies first for layer caching.
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --upgrade pip && pip install -r ./backend/requirements.txt

# Copy backend source and canonical dataset (unmodified JSON + CSV).
COPY backend ./backend
COPY dataset ./dataset

WORKDIR /app/backend

EXPOSE 8000

# Run migrations, idempotently seed dataset, then launch FastAPI + /mcp server.
CMD ["sh", "-c", "alembic upgrade head && python -m app.scripts.seed && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
