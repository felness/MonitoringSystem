FROM python:3.11-slim AS base
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY shared/ /shared/
RUN pip install --no-cache-dir /shared/

COPY services/analysis/requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt

COPY services/analysis/analysis/ /app/analysis/

CMD ["uvicorn", "analysis.main:app", "--host", "0.0.0.0", "--port", "8000"]
