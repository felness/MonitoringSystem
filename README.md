# Reputation Monitor

Система мониторинга репутации компаний в новостном потоке: сбор из RSS / HTML / Telegram, NER и привязка к компаниям, тональность и репутационный скор, дашборд и in-app алерты.

---

## Содержание

- [Стек](#стек)
- [Архитектура](#архитектура)
- [Требования](#требования)
- [Быстрый старт](#быстрый-старт)
- [Модели ONNX](#модели-onnx)
- [Переменные окружения](#переменные-окружения)
- [Порты (dev)](#порты-dev)
- [Структура репозитория](#структура-репозитория)
- [Миграции БД](#миграции-бд)
- [Локальная разработка фронтенда](#локальная-разработка-фронтенда)

---

## Стек

| Слой        | Технологии |
|------------|------------|
| Frontend   | React 18, Vite, TypeScript, Tailwind, React Router, TanStack Query (где используется), Axios, Recharts |
| API        | FastAPI, Pydantic v2, SQLAlchemy 2 (async), `python-jose`, bcrypt |
| Workers    | Kafka consumer/producer, ONNX Runtime, опционально GigaChat (langchain-gigachat) |
| Данные     | PostgreSQL 16, Liquibase, Apache Kafka (KRaft) |
| Инфра      | Docker Compose, Nginx (прод-сборка фронта) |

Общий пакет **`shared`**: ORM-модели, сессия БД, Kafka-схемы, логирование, базовый `BaseConfig`.

---

## Архитектура

```
                    ┌──────────────────────────────────────────────────────────┐
                    │                     PostgreSQL                           │
                    └────────────▲───────────────────────────────▲────────────┘
                                 │                               │
    ┌──────────────┐   parsed_news (Kafka)   ┌──────────────┐     │
    │   parsing    │ ──────────────────────► │   analysis   │     │
    │ RSS/HTML/TG  │                         │ NER, linker, │     │
    └──────────────┘                         │ sentiment,   │     │
           │                                 │ score calc   │     │
           └─────────────────────────────────┴──────────────┘     │
                                                                  │
┌──────────────┐  REST + JWT   ┌──────────────┐  REST + JWT       │
│   frontend   │ ◄───────────► │   backend    │ ─────────────────┘
│  React/Vite  │               │ auth,        │
└──────┬───────┘               │ companies,   │
       │                       │ monitoring   │
       │ REST + JWT            └──────────────┘
       │         ┌──────────────┐
       ├────────►│  dashboard   │  агрегаты, источники (read-only API)
       │         └──────────────┘
       │
       │ REST + JWT
       └────────►┌──────────────┐
                 │  alerting    │  детекторы + уведомления в БД + API списка
                 └──────────────┘
```

**Поток данных.** Парсинг пишет новости в БД и шлёт в Kafka батчи `news_item_id`. Сервис **analysis** читает `parsed_news`, прогоняет NER, линковку компаний (fuzzy + GigaChat), тональность (ONNX + при необходимости GigaChat), пересчитывает репутационный скор и историю скора.

**Alerting** не зависит от отдельного Kafka-топика со скорами: воркер периодически читает PostgreSQL и создаёт записи в `alert_notification`. Пользователь забирает их через API alerting-сервиса.

---

## Kafka

| Топик         | Продьюсер | Консьюмер | Назначение |
|---------------|-----------|-----------|------------|
| `parsed_news` | parsing   | analysis  | Батчи идентификаторов новостей для обработки |

Топик `risk_scores` объявлен в `shared` для возможного расширения; текущий alerting использует БД.

---

## Требования

- Docker и Docker Compose v2
- Сеть Docker `rm-net` создаётся базовым compose-файлом (`driver: bridge`, `name: rm-net`)
- Для **Telegram** (опционально): сессия Telethon на хосте, см. `services/parsing/scripts/telegram_login_once.py`
- Файлы **`.env`** в каталогах сервисов . См. раздел [Переменные окружения](#переменные-окружения).

---

## Быстрый старт

```bash
# 1. Инфраструктура: Postgres, Kafka, Liquibase, сиды источников, parsing, analysis
docker compose up -d

# 2. Полный стек с dev-оверлеем: backend, dashboard, alerting, frontend
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
```

Порядок при первом развёртывании:

1. Убедиться, что в `services/analysis/analysis/models/` лежат экспортированные **`*.onnx`** (см. [Модели ONNX](#модели-onnx)) — иначе analysis не сможет грузить NER/sentiment.
2. Заполнить `.env` у **backend**, **analysis**, **parsing**, **dashboard**, **alerting** (общий `JWT_SECRET_KEY` для backend / dashboard / alerting).
3. При необходимости: `docker compose up liquibase` если миграции ещё не применялись (обычно поднимается вместе с шагом 1).

UI: по умолчанию фронт на порту **80**, API бэкенда проксируется как **`/api`** (см. `infra/nginx/nginx.conf`).

Пересборка одного сервиса:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up backend -d --build
```

---

## Модели ONNX

Веса **не хранятся в Git** (см. `.gitignore`: `services/analysis/analysis/models/**/*.onnx`).

Экспорт на машине разработчика (из каталога сервиса analysis, с установленными зависимостями Poetry):

```bash
cd services/analysis
poetry run python -m analysis.ner.export
poetry run python -m analysis.sentiment.export
```

Ожидаемые пути (монтируются в контейнер как `/models`):

- `analysis/models/ner_model/1/model.onnx`
- `analysis/models/sentiment_model/1/model.onnx`

Рядом обычно лежат `labels.json` из скриптов экспорта — их можно коммитить.

---

## Переменные окружения

Создай файлы `.env` локально (шаблоны `.env.example` в репозитории могут отсутствовать — ориентируйся на `Field(..., alias=...)` в `config.py` каждого сервиса).

| Сервис    | Обязательные / важные переменные |
|-----------|----------------------------------|
| **backend** | `DATABASE_URL`, `JWT_SECRET_KEY`, при необходимости `DADATA_API_KEY`, `GIGACHAT_API_KEY`, SMTP |
| **analysis** | `DATABASE_URL`, `KAFKA_BOOTSTRAP_SERVERS`, `GIGACHAT_API_KEY`, `NER_MODEL_PATH`, `SENTIMENT_MODEL_PATH` |
| **parsing** | `DATABASE_URL`, `KAFKA_*`, для TG: `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, `TELEGRAM_SESSION_NAME` |
| **dashboard** | `DATABASE_URL`, `JWT_SECRET_KEY` (тот же, что у backend) |
| **alerting** | `DATABASE_URL`, `JWT_SECRET_KEY`, `ALERT_POLL_INTERVAL_SEC` (опционально) |

Корневой `.env` в dev часто подключается вторым `env_file` в compose — удобно для портов и общих флагов.

---

## Порты (dev)

| Сервис    | Хост-порт по умолчанию |
|-----------|-------------------------|
| frontend  | 80                      |
| backend   | 8001                    |
| parsing   | 8002                    |
| analysis  | 8003                    |
| dashboard | 8004                    |
| alerting  | 8005                    |
| postgres  | 5432                    |
| kafka     | 29092 (EXTERNAL)        |

Порты переопределяются переменными `*_PORT` в корневом `.env`.

---

## Структура репозитория

```
MonitoringSystem/
├── db/
│   ├── changelog/           # Liquibase YAML
│   └── sources/             # SQL-сиды источников
├── shared/shared/           # Общий Python-пакет
├── services/
│   ├── backend/             # FastAPI: auth, компании, мониторинг, настройки алертов
│   ├── frontend/            # React SPA
│   ├── parsing/             # Планировщик, парсеры, Kafka producer
│   ├── analysis/            # NER, linker, sentiment, score calculator
│   ├── dashboard/           # Агрегированная аналитика и список источников
│   └── alerting/            # Детекторы + API уведомлений
├── infra/
│   ├── nginx/               # Конфиг reverse proxy
│   └── kafka/               # init-topics.sh
├── docker-compose.yml       # База: infra + parsing + analysis
└── docker-compose.dev.yml   # + backend, dashboard, alerting, frontend
```

---

## Миграции БД

```bash
docker compose up liquibase
```

Changelog: `db/changelog/db.changelog-master.yaml`.

---

## Локальная разработка фронтенда

```bash
cd services/frontend
npm ci
npm run dev
```

Vite прокси (`vite.config.ts`):

- `/api` → backend (по умолчанию `http://localhost:8001`)
- `/dashboard` → dashboard (`8004`), `/alerting` → alerting (`8005`)

Переменные `VITE_API_TARGET`, `VITE_DASHBOARD_TARGET`, `VITE_ALERTING_TARGET` при необходимости переопределяют цели прокси.

---

## Безопасность и Git

- Не коммить `.env`, `*.session`, ONNX-веса, `node_modules`, `dist`.
- Для продакшена заменить дефолтные пароли Postgres и `JWT_SECRET_KEY`.

---

## Лицензия и авторство

Проект в рамках ВКР / учебного использования.
