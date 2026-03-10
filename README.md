# Reputation Monitor

Микросервисная система мониторинга репутационных рисков.

## Архитектура

```
┌─────────────┐     REST      ┌──────────────┐
│  frontend   │ ◄───────────► │   backend    │  auth, компании, источники
│ React+Vite  │               └──────────────┘
│             │     REST      ┌──────────────┐
│             │ ◄───────────► │  dashboard   │  агрегаты, лента, тренды
└─────────────┘               └──────────────┘
                                      ▲
                                      │ PostgreSQL (read)
                                      │
┌─────────────┐  parsed_news  ┌──────────────┐  risk_scores  ┌──────────────┐
│   parsing   │ ──────────►   │   analysis   │ ──────────►   │   alerting   │
│ HTML+TG     │    Kafka      │ NER+agents   │    Kafka      │ email+tg     │
└─────────────┘               └──────────────┘               └──────────────┘
       │                             │
       └──────────┬──────────────────┘
                  ▼
            PostgreSQL
```

## Kafka топики

| Топик          | Продьюсер | Консьюмер | Содержимое                        |
|----------------|-----------|-----------|-----------------------------------|
| `parsed_news`  | parsing   | analysis  | Батч из 100 `news_item_id`        |
| `risk_scores`  | analysis  | alerting  | Скор + риск-уровень по компании   |

## Быстрый старт

```bash
# 1. Поднять инфраструктуру (postgres, kafka, liquibase)
docker compose up -d

# 2. Поднять все сервисы
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d
```

## Структура

```
reputation-monitor/
├── db/changelog/          # Liquibase миграции
├── shared/                # Общий Python-пакет (ORM, Kafka, hashing, logging)
├── services/
│   ├── backend/           # FastAPI: auth, компании, источники
│   ├── parsing/           # Парсинг HTML+Telegram, Kafka producer
│   ├── analysis/          # NER + многоагентный скоринг, Kafka consumer
│   ├── dashboard/         # REST API дашбордов и агрегатов
│   ├── alerting/          # Уведомления по risk_scores
│   └── frontend/          # React + Vite + React Router
└── infra/
    ├── nginx/             # Reverse proxy конфиг
    └── kafka/             # Скрипт инициализации топиков
```

## Порты (dev)

| Сервис    | Порт  |
|-----------|-------|
| frontend  | 80    |
| backend   | 8001  |
| parsing   | 8002  |
| analysis  | 8003  |
| dashboard | 8004  |
| alerting  | 8005  |
| postgres  | 5432  |
| kafka     | 29092 |
