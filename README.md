# Reputation Monitor

Система автоматического мониторинга репутационных рисков компаний в новостном потоке. Собирает материалы из RSS-лент, HTML-страниц и Telegram-каналов, прогоняет их через многоступенчатый NLP-конвейер и формирует репутационный скор с историей, алертами и аналитическими отчётами.

---

## Содержание

- [Что умеет система](#что-умеет-система)
- [Высокоуровневая архитектура](#высокоуровневая-архитектура)
- [Поток данных end-to-end](#поток-данных-end-to-end)
- [Выбор моделей](#выбор-моделей)
- [ML-конвейер](#ml-конвейер)
  - [NER — извлечение именованных сущностей](#ner--извлечение-именованных-сущностей)
  - [Линковка компаний](#линковка-компаний)
  - [Тональность (Aspect-Based Sentiment Analysis)](#тональность-aspect-based-sentiment-analysis)
  - [Репутационный скор](#репутационный-скор)
  - [GigaChat и circuit breaker](#gigachat-и-circuit-breaker)
- [Алертинг](#алертинг)
- [Дедупликация контента](#дедупликация-контента)
- [Стек технологий](#стек-технологий)
- [Структура репозитория](#структура-репозитория)
- [База данных](#база-данных)
- [ONNX-модели](#onnx-модели)

---

## Что умеет система

- **Парсинг** из трёх типов источников: RSS/Atom-ленты, HTML-страницы (с пагинацией), Telegram-каналы через MTProto (Telethon)
- **NER со sliding window** — именованные сущности из полного текста статьи без обрезки
- **Двухэтапная линковка** найденных сущностей с компаниями из базы: быстрый fuzzy-match → GigaChat для неуверенных случаев
- **Aspect-based sentiment** — тональность по отношению к конкретной компании, а не ко всей новости
- **Репутационный скор 0–100** с экспоненциальным временны́м decay, весами источников и мультипликаторами категорий риска
- **История скора** — точки пишутся не чаще раза в час, доступны графики за 7/14/30 дней
- **Алерты** двух типов: падение скора ниже порога и всплеск негатива; доставка через email (Brevo SMTP) и WebSocket в реальном времени
- **GigaChat-отчёты** — аналитическое резюме за выбранный период + экспорт в PDF с кириллическим шрифтом (DejaVu)
- **Дашборд** с агрегированной статистикой, топами компаний и распределением рисков
- **Поиск и фильтрация** новостей по тональности, источнику и заголовку
- **Тёмная тема** с сохранением в localStorage и автоопределением системных настроек

---

## Высокоуровневая архитектура

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                               PostgreSQL 16                                 │
│  app_user · company · source · news_item · news_sentiment · alert_notification │
└──────▲────────────────────────────────────────────────────────▲─────────────┘
       │                                                         │
       │  SQL (async)                                    SQL (async)
       │                                                         │
┌──────┴───────┐   Kafka topic    ┌──────────────────────────────┴──────────┐
│   parsing    │  parsed_news     │                 analysis                 │
│              │ ───────────────► │                                          │
│  RSS parser  │  (news_item_id   │  1. NER (ONNX, sliding window)           │
│  HTML parser │   батчами)       │  2. CompanyLinker (fuzzy + GigaChat)     │
│  Telegram    │                  │  3. SentimentWorker (ONNX + GigaChat)    │
│  (Telethon)  │                  │  4. ScoreCalculator (формула с decay)    │
└──────────────┘                  └─────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────────────────────┐
│                              nginx reverse proxy                             │
│   /api → backend   /dashboard/api → dashboard   /alerting/api → alerting   │
│   /alerting/api/v1/ws → alerting (WebSocket upgrade)                        │
└──────────────────────────────────────────────────────────────────────────────┘
        ▲                   ▲                        ▲
        │ REST + JWT         │ REST + JWT              │ REST + JWT + WS
        │                   │                        │
┌───────┴───────────────────┴────────────────────────┴───────────────────────┐
│                         frontend  (React 18 + Vite)                        │
│  MonitoringPage · MonitoringDetailPage · DashboardPage · CompaniesPage     │
│  ProfilePage · CabinetPage · SourcesPage                                   │
└─────────────────────────────────────────────────────────────────────────────┘

┌───────────────┐
│   alerting    │  периодически опрашивает PostgreSQL,
│               │  создаёт alert_notification,
│               │  шлёт email + WebSocket push
└───────────────┘
```

**Сервисы и их роль:**

| Сервис | Роль |
|---|---|
| **parsing** | Планировщик задач, парсеры трёх типов, Kafka producer. Telegram-парсер персистит `min_id` после каждого прохода — не перечитывает старые сообщения |
| **analysis** | Четыре независимых asyncio-воркера: NER → линковка → sentiment → скор. Общаются только через PostgreSQL |
| **backend** | FastAPI: регистрация/авторизация (JWT HS256), CRUD компаний, мониторинг с историей скора, генерация отчётов через GigaChat |
| **dashboard** | Read-only FastAPI: агрегированная статистика, топы, список источников. Один JWT_SECRET_KEY с backend |
| **alerting** | Детекторы двух типов + REST API уведомлений + WebSocket endpoint |
| **frontend** | React SPA с dark mode, мобильным sidebar и real-time уведомлениями |
| **shared** | Общий Python-пакет: ORM-модели, сессия БД, Kafka-схемы, логирование, circuit breaker |

---

## Поток данных end-to-end

```
Источник (RSS / HTML / Telegram)
        │
        ▼
  FetchService.run_source()
        │
        ├─ RawItem (дедупликация по external_id или url)
        ├─ NewsItem (дедупликация по url_hash → text_hash → simhash)
        └─ Kafka: push(news_item_id)
                │
                ▼
        NewsConsumer (Kafka)
                │
                ▼
        NerClient.predict_batch()          ← ONNX: Davlan/bert-base-multilingual-cased-ner-hrl
        Sliding window по 128 токенов,     ← полный текст без обрезки
        перекрытие 32 токена
                │
                ▼
        NewsNerResult → сохранить сущности
                │
                ▼
        CompanyLinker (polling БД)
         Stage 1: rapidfuzz + pymorphy3    ← лемматизация, порог 88/100
         Stage 2: GigaChat API             ← батч уникальных сущностей, чанки по 30
                │
                ▼
        NewsCompanyLink (метод, confidence, evidence)
                │
                ▼
        SentimentWorker (polling БД)
         Stage 1: ONNX sentiment model     ← seara/rubert-tiny2-russian-sentiment
           извлечение релевантных          ← предложения с упоминанием компании
           предложений с контекстом        ← ±2 предложения вокруг совпадения
         Stage 2: GigaChat                 ← только для neutral с conf < 0.60
         Risk category: GigaChat           ← только для negative
                │
                ▼
        NewsSentiment (label, score, risk_category, analyzed_text)
                │
                ▼
        ScoreCalculator (polling, раз в минуту)
                │
                ▼
        CompanyReputationScore  +  CompanyReputationScoreHistory (раз в час)
                │
                ▼
        AlertDetector (каждые 5 минут)
         score_drop / negative_spike
                │
                ├─ AlertNotification → БД
                ├─ EmailChannel → Brevo SMTP
                └─ WSManager → WebSocket push
```

---

## Выбор моделей

### NER — извлечение именованных сущностей

Задача: найти упоминания организаций в русскоязычном тексте новости.

| Модель | Параметры | Плюсы | Минусы |
|---|---|---|---|
| `DeepPavlov/rubert-base-cased-ner` | 180M | Обучена специально на русском (BSNLP, Collection5) | Часто путает юрлица с геолокациями; аббревиатуры (`ЦБ`, `ФАС`) нередко пропускает |
| `Davlan/bert-base-multilingual-cased-ner-hrl` | 180M | Мультиязычная, хорошо работает на русском, теги `B-ORG` + `B-LOC` | Не специализирована на русском |
| `ai-forever/ruBert-base` | 180M | Лучшая русскоязычная база | Требует дообучения на NER-задаче — готовых NER-весов нет |

**Выбор: `Davlan/bert-base-multilingual-cased-ner-hrl`**

Ключевой инсайт: российские компании в новостях — особенно аббревиатуры («ЦБ», «ФАС», «РЖД») — мультиязычная модель нередко тегирует как `LOC` вместо `ORG`. Это не баг, а особенность: в реализации оба тега принимаются как сущности-кандидаты, что увеличивает полноту (recall) без потери точности на финальном этапе линковки. DeepPavlov давала больше пропусков именно на сокращённых и составных названиях.

---

### Sentiment — тональность по отношению к компании

Задача: 3-классовая классификация (`positive` / `neutral` / `negative`) для контекстного фрагмента текста.

| Модель | Размер ONNX | F1 (SentiRuEval) | Плюсы | Минусы |
|---|---|---|---|---|
| `blanchefort/rubert-base-cased-sentiment` | ~400 МБ | ~0.83 | Высокое качество | Медленный инференс на CPU (~4–5 с на батч из 50) |
| `seara/rubert-tiny2-russian-sentiment` | ~15 МБ | ~0.78 | Быстрый, лёгкий, достаточное качество | Чуть слабее на нейтральном классе |
| `cardiffnlp/twitter-xlm-roberta-base-sentiment` | ~1.1 ГБ | — | Мультиязычный | Обучен на твитах, плохо переносится на новостные тексты |

**Выбор: `seara/rubert-tiny2-russian-sentiment`**

Размер имеет значение: сервис `analysis` работает на CPU в Docker-контейнере и обрабатывает батчи по 50 пар (новость, компания). `rubert-base` давал ~4–5 с на батч, `rubert-tiny2` — ~0.4 с при разнице в F1 около 5 п.п. Разрыв в качестве компенсируется Stage 2 через GigaChat: модель подключается только для неуверенных предсказаний (`neutral` с confidence < 0.60), что на практике составляет ~15–20 % случаев.

---

### GigaChat — линковка, уточнение тональности, генерация отчётов

Задача: сопоставить нераспознанные fuzzy-матчингом сущности с компаниями, уточнить спорные sentiment-метки, сформировать связный аналитический текст.

| Модель | Качество русского | Юрисдикция данных | Стоимость |
|---|---|---|---|
| `GPT-4o` (OpenAI) | Высокое | Данные уходят за рубеж | Высокая |
| `YandexGPT Pro` | Высокое, специализация на РФ | Российская | Средняя |
| `GigaChat-2-Max` (Sber) | Высокое, специализация на РФ | Российская инфраструктура | Средняя |
| `Mistral-7B` (self-hosted) | Среднее на русском | Локально | Требует GPU |

**Выбор: `GigaChat-2-Max`**

Три критерия: (1) **качество на русских реалиях** — лучшее понимание падежных форм юридических названий, аббревиатур госорганов, отраслевой лексики; (2) **юрисдикция** — данные остаются в российской инфраструктуре, что критично при мониторинге корпоративной информации; (3) **интеграция** — нативная поддержка через `langchain-gigachat` без дополнительных обёрток.

GigaChat используется точечно — только там, где детерминированные алгоритмы не справляются: нераспознанные сущности (~15–35 % от NER-вывода), пограничный нейтральный sentiment, генерация связного текста отчёта. Это позволяет контролировать затраты и не создавать жёсткой зависимости от внешнего API в основном потоке обработки.

---

## ML-конвейер

### NER — извлечение именованных сущностей

**Модель:** `Davlan/bert-base-multilingual-cased-ner-hrl`, конвертированная в ONNX.

Задача — найти в тексте новости упоминания организаций (теги `B-ORG`, `I-ORG`) и локаций (`B-LOC`, `I-LOC`, поскольку мультиязычная модель часто тегирует российские компании как LOC). Извлечённые токены склеиваются обратно с учётом WordPiece-префиксов `##`.

**Sliding window для длинных статей.** BERT ограничен 128 токенами. Вместо обрезки текст разбивается на перекрывающиеся окна:

```
window_capacity = 128 − 2  (минус [CLS] и [SEP])
stride = window_capacity − 32  (перекрытие 32 токена)

для каждого окна [start : start + 94]:
    → токенизация + инференс ONNX
    → _extract_orgs(tokens, label_ids)
    → добавить в общий список (с дедупликацией)
```

Перекрытие в 32 токена страхует от ситуации, когда название компании попадает на границу окна и разрезается пополам.

**Постобработка:** фильтрация по минимальной длине (3 символа) и стоп-листу (`РИА Новости`, `ТАСС`, `Москва` и т.д.).

**Инференс:** синхронный `ort.InferenceSession.run()` вынесен в `ThreadPoolExecutor`, чтобы не блокировать asyncio event loop. Приоритет провайдеров: CUDA → CoreML → CPU.

---

### Линковка компаний

Найденные NER-сущности нужно сопоставить с конкретными компаниями из базы. Задача нетривиальна: «ЦБ РФ», «Центробанк» и «Банк России» — одна и та же компания; «Сбербанка» — это «Сбербанк» в родительном падеже.

**Stage 1 — fuzzy matching:**
- Все названия компаний и их алиасы лемматизируются через `pymorphy3` (приводятся к именительному падежу единственного числа)
- Сущность также лемматизируется и сравнивается с индексом через `rapidfuzz.fuzz.WRatio`
- Порог совпадения: 88/100. Уверенность присвоенной связи: 0.80

**Stage 2 — GigaChat для неуверенных:**
- Сущности, не прошедшие fuzzy-порог, батчируются (уникальные, чанки по 30)
- Один запрос к GigaChat содержит список компаний с алиасами + список сущностей
- Модель возвращает JSON-маппинг `{сущность: company_id | null}`
- Валидация: ID проверяется против реального списка (галлюцинации игнорируются)
- Уверенность связи через GigaChat: 0.90. Все вызовы логируются в `gigachat_link_log`

**Кэш компаний** обновляется не чаще раза в 5 минут — список компаний меняется редко.

---

### Тональность (Aspect-Based Sentiment Analysis)

Стандартный sentiment analysis даёт тональность всей статьи. Нас интересует тональность **по отношению к конкретной компании** — один текст может быть негативным для одной компании и позитивным для другой.

**Извлечение релевантного контекста:**
```python
sentences = split_by_punctuation(text)
relevant = {i for i, sent in enumerate(sentences)
            if any(alias in sent.lower() for alias in company_aliases)}
# Добавляем ±2 предложения вокруг каждого совпадения (контекстное окно)
context = " ".join(sentences[i] for i in sorted(expand(relevant, window=2)))
context = context[:512]  # ограничение для модели
```

**Stage 1 — ONNX-модель** (`seara/rubert-tiny2-russian-sentiment`):
- Вход: контекстный фрагмент
- Выход: `positive` / `neutral` / `negative` + уверенность 0–1
- Модель маленькая (~15 МБ), работает быстро на CPU

**Stage 2 — GigaChat для неоднозначных:**
- Условие: `label == "neutral" AND confidence < 0.60`
- Батч-запрос: список пар (компания, фрагмент) → JSON `{idx: "positive"|"negative"|"neutral"}`

**Категория риска — GigaChat только для negative:**
- Категории: `financial` / `legal` / `reputational` / `operational` / `none`
- Используется при расчёте скора как мультипликатор тяжести

---

### Репутационный скор

Скор 0–100 рассчитывается по всем новостям за скользящее окно (30 дней по умолчанию).

**Формула:**

```
для каждой новости i:

  sentiment_value  =  +1.0  (positive)
                    |   0.0  (neutral)
                    |  -1.0  (negative)

  source_weight    =  1.0  (rss / html)
                    |  0.7  (telegram)
                    |  0.5  (прочие)

  confidence       =  уверенность модели, 0..1

  time_decay       =  exp( −days_since_published / window_days )
                      → свежие новости весят больше

  risk_multiplier  =  1.4  (legal)      ┐
                    |  1.3  (financial)  ├ только для negative
                    |  1.2  (reputational)
                    |  1.1  (operational)
                    └  1.0  (none / positive / neutral)

  weight_i = source_weight × confidence × time_decay × risk_multiplier

──────────────────────────────────────────────────────
raw   = Σ(sentiment_value_i × weight_i) / Σ(weight_i)   → [-1, +1]
score = (raw + 1) / 2 × 100                              → [0, 100]

Если новостей нет → score = 50.0  (нейтральный baseline)
```

**Интерпретация:**
- 70–100 — хорошая репутация (зелёный)
- 40–70 — умеренная (жёлтый)
- 0–40 — критическая (красный)

История скора пишется не чаще одного раза в час, что даёт плавные временны́е ряды для графиков.

---

### GigaChat и circuit breaker

GigaChat используется в трёх местах: линковка компаний, уточнение sentiment, генерация отчётов. При сбоях API (таймаут 60 с, 503, сеть) каждый из воркеров раньше мог бесконечно накапливать ошибки.

**Circuit breaker** (реализован в `shared/shared/circuit_breaker.py`):

```
CLOSED ──(3 ошибки подряд)──► OPEN ──(60 сек)──► HALF_OPEN
   ▲                                                  │
   └──────────────(успешный запрос)──────────────────┘
```

- В состоянии **OPEN** вызовы отклоняются мгновенно, без ожидания таймаута
- **HALF_OPEN** — один пробный запрос; успех → CLOSED, ошибка → OPEN
- Три независимых экземпляра: `gigachat-linker`, `gigachat-sentiment`, `gigachat-report`
- Thread-safe: `threading.Lock` внутри, совместим с asyncio через `run_in_executor`
- При открытом circuit в API-ответе возвращается 503 с временем до следующей попытки

---

## Алертинг

**AlertDetector** опрашивает PostgreSQL каждые 5 минут и проверяет два условия:

**Score drop** — скор компании упал ниже порога пользователя:
```sql
company_reputation_score.score < user_alert_setting.score_threshold
```
Дефолтный порог: 40. Дедупликация: не более одного алерта на пару (user, company) в 24 часа.

**Negative spike** — резкий всплеск негативных материалов:
```sql
negative_24h >= negative_7d_avg × spike_factor
AND negative_24h >= spike_min
```
Дефолт: `spike_factor = 2.0`, `spike_min = 3`. Означает: за сутки негатива вдвое больше среднесуточного за неделю, и это не единичная новость.

**Доставка** для каждого сработавшего алерта — три независимых канала:
1. Запись в `alert_notification` (in-app)
2. HTML-письмо через Brevo SMTP с `aiosmtplib.send()` (async, не блокирует)
3. WebSocket push в `WSManager` — connected-клиенты получают уведомление немедленно

Если один канал упал — остальные продолжают работать. Frontend переподключается к WebSocket с интервалом 5 сек при разрыве и использует polling как fallback.

---

## Дедупликация контента

Одна и та же новость может появиться в нескольких RSS-лентах или при повторном парсинге. Система использует три уровня дедупликации:

| Уровень | Ключ | Место |
|---|---|---|
| 1 | `(source_id, external_id)` или `(source_id, url)` | `raw_item`, ON CONFLICT DO NOTHING |
| 2 | `url_hash` — SHA-256 от канонического URL | `news_item`, проверка перед вставкой |
| 3 | `text_hash` — SHA-256 от нормализованного текста | `news_item`, проверка перед вставкой |
| 4 | `simhash` — 64-битный simhash текста | хранится, готов для near-duplicate detection |

Telegram-парсер дополнительно сохраняет `min_id` после каждого прохода в `source.config` (JSONB). При следующем запуске `iter_messages(min_id=...)` не перечитывает уже обработанные сообщения.

---

## Стек технологий

| Слой | Технологии |
|---|---|
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS (dark mode), Zustand, React Router v6, Recharts, Axios |
| **API** | FastAPI, Pydantic v2, SQLAlchemy 2 (async + asyncpg), python-jose, bcrypt, fpdf2 |
| **ML** | ONNX Runtime, Transformers (tokenizer), pymorphy3, rapidfuzz, langchain-gigachat |
| **Парсинг** | aiohttp, feedparser, BeautifulSoup4, Telethon (MTProto) |
| **Транспорт** | Apache Kafka (KRaft, без ZooKeeper), aiokafka, WebSocket (FastAPI + стандартная библиотека) |
| **БД** | PostgreSQL 16, Liquibase (миграции), JSONB для конфигов и payload'ов |
| **Алертинг** | aiosmtplib, Brevo SMTP relay, кастомный circuit breaker |
| **Инфра** | Docker Compose (два файла: инфра + сервисы), nginx reverse proxy, общий Python-пакет `shared` |

---

## Структура репозитория

```
MonitoringSystem/
│
├── shared/                          # Общий Python-пакет (устанавливается в каждый сервис)
│   └── shared/
│       ├── db/
│       │   ├── models.py            # Все ORM-модели (SQLAlchemy 2)
│       │   └── session.py           # Фабрика async-сессий
│       ├── kafka/                   # Схемы сообщений Kafka
│       ├── circuit_breaker.py       # Thread-safe circuit breaker
│       ├── hashing.py               # url_hash, text_hash, simhash
│       └── logging.py               # Структурированное логирование (structlog)
│
├── services/
│   ├── backend/                     # FastAPI: auth, компании, мониторинг, отчёты
│   │   └── backend/
│   │       ├── api/v1/              # auth · companies · monitoring · alert_settings
│   │       ├── repositories/        # Запросы к БД
│   │       ├── services/            # Интеграция DaData
│   │       └── fonts/               # DejaVu TTF для PDF (кириллица)
│   │
│   ├── analysis/                    # ML-конвейер
│   │   └── analysis/
│   │       ├── workers/
│   │       │   ├── news_consumer.py      # Kafka consumer + NER
│   │       │   ├── company_linker.py     # Fuzzy + GigaChat линковка
│   │       │   ├── sentiment_worker.py   # ONNX + GigaChat sentiment
│   │       │   └── score_calculator.py   # Формула репутационного скора
│   │       ├── ner/
│   │       │   ├── client.py        # NerClient (ONNX, sliding window)
│   │       │   └── export.py        # HuggingFace → ONNX конвертер
│   │       └── sentiment/
│   │           ├── client.py        # SentimentClient (ONNX)
│   │           └── export.py
│   │
│   ├── parsing/                     # Планировщик и парсеры
│   │   └── parsing/
│   │       ├── parsers/
│   │       │   ├── rss/             # RSS/Atom (feedparser + aiohttp)
│   │       │   ├── html/            # HTML scraper (BeautifulSoup)
│   │       │   └── telegram/        # Telegram (Telethon MTProto)
│   │       ├── services/
│   │       │   └── fetch_service.py # Оркестрация: raw → news → kafka
│   │       └── repositories/
│   │           └── parsing_repos.py # SourceRepository (+ update_config)
│   │
│   ├── alerting/                    # Детекторы + уведомления
│   │   └── alerting/
│   │       ├── workers/
│   │       │   └── alert_detector.py    # score_drop + negative_spike
│   │       ├── channels/
│   │       │   └── email.py             # aiosmtplib + HTML-шаблон
│   │       ├── ws_manager.py            # WebSocket connection pool
│   │       └── api/v1/
│   │           ├── notifications.py     # REST API уведомлений
│   │           └── ws.py                # WebSocket endpoint (JWT auth)
│   │
│   ├── dashboard/                   # Read-only аналитика
│   │   └── dashboard/api/v1/
│   │       └── dashboard.py         # stats · sources · companies overview
│   │
│   └── frontend/                    # React SPA
│       └── src/
│           ├── pages/cabinet/       # Все страницы кабинета
│           ├── components/          # Layout (sidebar + dark mode + mobile)
│           ├── api/                 # TypeScript API-клиенты
│           ├── hooks/
│           │   └── useTheme.ts      # Dark mode (localStorage + prefers-color-scheme)
│           └── store/
│               └── authStore.ts     # Zustand: пользователь + JWT
│
├── db/
│   ├── changelog/                   # Liquibase YAML-миграции
│   └── sources/                     # SQL-сиды начальных источников
│
├── infra/
│   ├── nginx/nginx.conf             # Reverse proxy + WebSocket upgrade
│   └── kafka/init-topics.sh         # Создание топиков при старте
│
├── docker-compose.yml               # Инфраструктура: Postgres, Kafka, Liquibase, parsing, analysis
└── docker-compose.dev.yml           # Сервисы: backend, dashboard, alerting, frontend
```

---

## База данных

PostgreSQL 16, схема `public`. Миграции через Liquibase.

```
app_user ──┬── user_company ──────────────────────────► company ──┬── company_alias
           ├── user_alert_setting                                  ├── company_reputation_score
           └── alert_notification ──► company                     └── company_reputation_score_history

source ──► source_fetch_run
source ──► raw_item ──► news_item ──┬── news_ner_result
                                    ├── news_company_link ──► company
                                    └── news_sentiment ──► company

gigachat_link_log  (аудит вызовов GigaChat при линковке)
task_queue         (универсальная очередь, зарезервировано)
```

**Ключевые решения:**
- `source.config` — JSONB: гибкая конфигурация любого типа источника без ALTER TABLE. Telegram-парсер пишет сюда `min_id` после каждого прохода
- `news_item.text_tsv` — `tsvector` для полнотекстового поиска (GIN-индекс)
- `news_item.simhash` — 64-битный simhash для будущего near-duplicate detection
- `news_company_link.evidence` — JSONB с matched_text: аудит того, что именно совпало
- `gigachat_link_log` — полный аудит: какие сущности отправлены, что вернула модель, сколько длился вызов

---

## ONNX-модели

Веса не хранятся в Git. Экспорт из директории `services/analysis`:

```bash
# NER: Davlan/bert-base-multilingual-cased-ner-hrl → ONNX
poetry run python -m analysis.ner.export

# Sentiment: seara/rubert-tiny2-russian-sentiment → ONNX
poetry run python -m analysis.sentiment.export
```

Ожидаемые пути после экспорта:
```
analysis/models/ner_model/1/model.onnx
analysis/models/ner_model/1/labels.json
analysis/models/sentiment_model/1/model.onnx
analysis/models/sentiment_model/1/labels.json
```

Модели монтируются в контейнер как `/models`. При старте сервиса `analysis` в лог пишется `ner_provider_selected` с выбранным провайдером ONNX Runtime (CUDA / CoreML / CPU).

---

## Тестирование ML-конвейера

Каждый этап аналитического пайплайна покрыт отдельным тестом. Подробная методология — в [TESTING.md](./TESTING.md).

| Тест | Тип | Что проверяет |
|------|-----|---------------|
| `test_score_formula.py` | pytest unit | Формула репутационного скора (decay, weights, risk) |
| `test_circuit_breaker.py` | pytest unit | Переходы CLOSED / OPEN / HALF_OPEN, thread safety |
| `evaluate_ner.py` | gold eval | Precision / Recall / F1 NER, сравнение sliding window vs truncation |
| `evaluate_sentiment.py` | gold eval | Confusion matrix, macro F1 по трём классам |
| `evaluate_linking.py` | gold eval | Fuzzy-matching: F1 по порогу, кривая качества |

**Быстрый запуск юнит-тестов** (без ML-моделей):

```bash
cd services/analysis
pytest tests/test_score_formula.py tests/test_circuit_breaker.py -v
```

---

## Лицензия

Проект разработан в рамках выпускной квалификационной работы.
