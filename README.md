# Reputation Monitor

Система мониторинга репутации компаний в новостном потоке: сбор из RSS / HTML / Telegram, NER и привязка к компаниям, тональность и репутационный скор, дашборд и in-app алерты.

---

## Содержание

- [Стек](#стек)
- [Архитектура](#архитектура)
- [Требования](#требования)
- [Быстрый старт](#быстрый-старт)
- [Модели ONNX](#модели-onnx)
  - [Режим выполнения (экспорт и инференс)](#режим-выполнения-экспорт-и-инференс)
- [Переменные окружения](#переменные-окружения)
- [Порты (dev)](#порты-dev)
- [Структура репозитория](#структура-репозитория)
- [Миграции БД](#миграции-бд)
- [Структура базы данных](#структура-базы-данных)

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
- Файлы **`.env`** в каталогах сервисов (не в Git). См. [Переменные окружения](#переменные-окружения).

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

Веса **не хранятся в Git** (см. `.gitignore`: ).

Экспорт на машине разработчика (каталог `services/analysis`, зависимости через Poetry):

```bash
cd services/analysis
poetry run python -m analysis.ner.export
poetry run python -m analysis.sentiment.export
```

Файлы появятся локально под `analysis/models/...` и монтируются в контейнер как `/models`.

Ожидаемые пути:

- `analysis/models/ner_model/1/model.onnx`
- `analysis/models/sentiment_model/1/model.onnx`

Рядом лежат `labels.json` из скриптов экспорта — их можно коммитить.

### Режим выполнения (экспорт и инференс)

**Экспорт PyTorch → ONNX** (`ner/export.py`, `sentiment/export.py`): конвертация выполняется на **CPU**. На Mac для загрузки модели в PyTorch может использоваться MPS, но `torch.onnx.export` на MPS не опирается — это ограничение PyTorch, а не проекта.

**Инференс в сервисе analysis** (классы `NerClient`, `SentimentClient`, ONNX Runtime):

| Этап | Поведение |
|------|-----------|
| Выбор устройства | Автоматически: `onnxruntime.get_available_providers()` |
| Приоритет провайдеров | 1) **CUDA** (NVIDIA + сборка ORT с CUDA) → 2) **CoreML** (часто на Apple Silicon при поддержке в сборке) → 3) **CPU** |
| Fallback | Если выбран CUDA или CoreML, **CPU** добавляется вторым провайдером на случай отказа графа на ускорителе |
| Конфигурация | Отдельных переменных в `.env` для «включить GPU» нет — всё определяется установленным пакетом `onnxruntime` / `onnxruntime-gpu` и окружением |

**Docker (типичный Linux-образ):** в контейнере обычно стоит **CPU-only** `onnxruntime` → инференс идёт на **CPU**. Для GPU нужны образ с драйверами NVIDIA, пакет **`onnxruntime-gpu`** и согласованные версии CUDA — в стандартном `Dockerfile` analysis это не настроено.

**Диагностика:** при старте NER в лог пишется событие `ner_provider_selected` с именем выбранного провайдера и платформой.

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

ORM-модели в коде: `shared/shared/db/models.py`.

---

## Структура базы данных

База: **PostgreSQL**, схема по умолчанию `public`. Ниже — логические группы таблиц и их роль в системе.

### Пользователи и доступ

| Таблица | Назначение |
|---------|------------|
| **`app_user`** | Учётные записи: email, хэш пароля (`bcrypt`), тип аккаунта (`individual` / `legal_entity`), ФИО или реквизиты юрлица, флаги верификации email и активности, токен верификации. |
| **`user_company`** | Связь многие-ко-многим: какие компании пользователь добавил в мониторинг (уникальная пара `user_id` + `company_id`). |

### Компании

| Таблица | Назначение |
|---------|------------|
| **`company`** | Справочник компаний: ИНН (уникальный), название, нормализованное имя для поиска, флаг активности. |
| **`company_alias`** | Псевдонимы и варианты названий компании (в т.ч. из DaData), вес и тип для матчинга при линковке. |

### Источники и сбор контента

| Таблица | Назначение |
|---------|------------|
| **`source`** | Источник новостей: имя, тип (`rss` / `html` / `telegram`), базовый URL, активность, интервал опроса, JSON-конфиг. |
| **`raw_item`** | Сырой материал с источника: внешний id, URL, время выборки, payload, опционально тело ответа, HTTP-статус, checksum. Уникальность по `(source_id, external_id)` и `(source_id, url)`. |
| **`news_item`** | Нормализованная новость: ссылка на источник и при необходимости на `raw_item`, заголовок, текст, даты публикации/сбора, хэши и simhash для дедупликации, полнотекстовый вектор `tsvector`, мягкое удаление. |
| **`source_fetch_run`** | Журнал проходов парсера по источнику: время старта/окончания, статус, агрегированная статистика, текст ошибки. |

### Анализ и репутация

| Таблица | Назначение |
|---------|------------|
| **`news_ner_result`** | Результат NER по новости: список извлечённых сущностей (JSON), имя модели, время обработки. Одна запись на `news_item_id`. |
| **`news_company_link`** | Связь «новость ↔ компания»: метод (`fuzzy` / `gigachat` и т.д.), уверенность, доказательства (JSON). Уникальная пара `news_item_id` + `company_id`. |
| **`news_sentiment`** | Тональность по отношению к компании: метка (`positive` / `negative` / `neutral`), уверенность, способ (`model` / `gigachat`), категория риска, фрагмент текста. Уникальная пара `news_item_id` + `company_id`. |
| **`company_reputation_score`** | Актуальный репутационный скор компании (0–100) и счётчики тональностей за скользящее окно; одна строка на компанию. |
| **`company_reputation_score_history`** | История снимков скора (для графиков): те же метрики + `calculated_at`; без ограничения «одна на компанию». |
| **`gigachat_link_log`** | Аудит вызовов GigaChat при линковке: batch, чанк, список сущностей, результат маппинга, модель, ошибка, длительность. |

### Алерты

| Таблица | Назначение |
|---------|------------|
| **`user_alert_setting`** | Пороги и флаги алертов на пользователя: минимальный скор для сигнала, множитель и минимум для всплеска негатива, включены ли уведомления. Одна строка на `user_id`. |
| **`alert_notification`** | In-app уведомления: тип (`score_drop`, `negative_spike`), заголовок, текст, прочитано ли, опциональная ссылка на компанию. |

### Очередь задач

| Таблица | Назначение |
|---------|------------|
| **`task_queue`** | Универсальная очередь: тип задачи, payload (JSON), статус, приоритет, отложенный запуск, счётчик попыток, блокировка воркером. |

### Связи между группами (кратко)

```
app_user ──┬── user_company ──► company
           ├── user_alert_setting
           └── alert_notification ──► company (опционально)

source ──► raw_item ──► news_item ──┬── news_ner_result
                                    ├── news_company_link ──► company
                                    └── news_sentiment ──► company

company ──┬── company_reputation_score
          ├── company_reputation_score_history
          └── company_alias
```

---

## Безопасность и Git

- Не коммить `.env`, `*.session`, ONNX-веса, `node_modules`, `dist`.
- Для продакшена заменить дефолтные пароли Postgres и `JWT_SECRET_KEY`.

---

## Лицензия и авторство

Проект в рамках ВКР / учебного использования.
