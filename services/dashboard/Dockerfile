FROM python:3.11-slim AS base
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

# ── shared package ──────────────────────────────────────────────────────
COPY shared/ /shared/
RUN pip install --no-cache-dir /shared/

# ── service deps ────────────────────────────────────────────────────────
COPY services/dashboard/requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt

# ── service source ──────────────────────────────────────────────────────
COPY services/dashboard/dashboard/ /app/dashboard/

CMD ["uvicorn", "dashboard.main:app", "--host", "0.0.0.0", "--port", "8000"]
