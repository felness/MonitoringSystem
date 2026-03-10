FROM python:3.11-slim AS base
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

# ── shared package ──────────────────────────────────────────────────────
COPY shared/ /shared/
RUN pip install --no-cache-dir /shared/

# ── service deps ────────────────────────────────────────────────────────
COPY services/alerting/pyproject.toml services/alerting/poetry.lock* /app/
RUN pip install --no-cache-dir poetry &&     poetry config virtualenvs.create false &&     poetry install --only main --no-interaction --no-ansi

# ── service source ──────────────────────────────────────────────────────
COPY services/alerting/alerting/ /app/alerting/

CMD ["uvicorn", "alerting.main:app", "--host", "0.0.0.0", "--port", "8000"]
