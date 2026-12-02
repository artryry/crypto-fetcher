# Crypto Fetcher

Fetches the Deribit index price for BTC/USD and ETH/USD every minute, stores it in PostgreSQL and serves it through a REST API.

- **Fetching:** Celery beat schedules one task per ticker every minute. The task calls Deribit's `public/get_index_price` with aiohttp and stores the ticker, the price and a UNIX timestamp.
- **API:** FastAPI, with three GET endpoints under `/api/v1/prices`. Each one takes a required `ticker` query parameter.
- **Stack:** Python 3.15, FastAPI, SQLAlchemy 2 (async, asyncpg), Alembic, Pydantic 2, Celery 5 with Redis, aiohttp, PostgreSQL 15, Docker Compose.

## Contents

- [Quick start](#quick-start)
- [Deployment](#deployment)
  - [1. Configure the environment](#1-configure-the-environment)
  - [2. Build and start](#2-build-and-start)
- [API](#api)
- [Tests](#tests)
- [Project layout](#project-layout)
- [Design decisions](#design-decisions)

---

## Quick start

You need Docker with Compose v2. Host ports `5432`, `6379` and `8000` must be free.

```bash
git clone https://github.com/artryry/crypto-fetcher.git crypto_fetcher
cd crypto_fetcher
cp .env.example .env
docker compose up --build -d
```

The first fetch runs at the start of the next minute. After that:

```bash
curl "http://localhost:8000/api/v1/prices/latest?ticker=btc_usd"
```

```json
{"ticker":"btc_usd","price":"59678.56","timestamp":1796173619}
```

Swagger UI is at <http://localhost:8000/docs>.

---

## Deployment

### 1. Configure the environment

The `postgres` and `backend` containers both read their settings from `.env` in the repository root. This file is gitignored. Create it from the template:

```bash
cp .env.example .env
```

| Variable | Required | Default | Used by | Meaning |
|---|---|---|---|---|
| `POSTGRES_USER` | yes | none | `postgres` | Database user, created on first start |
| `POSTGRES_PASSWORD` | yes | none | `postgres` | That user's password |
| `POSTGRES_DB` | yes | none | `postgres` | Database name, created on first start |
| `DATABASE_URL` | yes | none | `backend` | `postgresql+asyncpg://<user>:<password>@postgres:5432/<db>` |
| `CELERY_BROKER_URL` | yes | none | `backend` | `redis://redis:6379/0` |
| `DERIBIT_BASE_URL` | no | `https://www.deribit.com/api/v2` | `backend` | Use `https://test.deribit.com/api/v2` for testnet |
| `DERIBIT_TIMEOUT_SECONDS` | no | `10.0` | `backend` | Total timeout for one Deribit request |
| `FETCH_EXPIRES_SECONDS` | no | `55` | `backend` | A scheduled fetch that hasn't started within this many seconds is dropped |
| `LOG_LEVEL` | no | `INFO` | `backend` | Log level for the API and the worker |


### 2. Build and start

```bash
docker compose up --build -d
```

Compose starts three containers:

| Service | Image | Host port | Role |
|---|---|---|---|
| `postgres` | `postgres:15.3-alpine` | `5432` | Database. Data lives in the `postgres_data` named volume. |
| `redis` | `redis:7.4-alpine` | `6379` | Celery broker |
| `backend` | built from `backend/Dockerfile` (`python:3.15-slim`) | `8000` | API, Celery worker and Celery beat |

`backend` waits until `postgres` (`pg_isready`) and `redis` (`redis-cli ping`) pass their healthchecks. Then it runs this start script:

```sh
set -e
alembic upgrade head
celery -A app.tasks.celery_app worker -B --loglevel=INFO &
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
```

The API, the worker and beat run in one container on purpose.

## API

- **Base URL:** `http://localhost:8000/api/v1`
- **Interactive docs:** `/docs` (Swagger UI), `/redoc`, `/openapi.json`
- **Tickers:** `btc_usd`, `eth_usd`

Each price has three fields:

| Field | Type | Meaning |
|---|---|---|
| `ticker` | string | `btc_usd` or `eth_usd` |
| `price` | string | Decimal price in USD, without trailing zeros (`"60500.75"`). Never a JSON float, so no precision is lost. |
| `timestamp` | integer | UNIX seconds, UTC: the time Deribit answered the request |

### `GET /prices/latest`

Returns the newest price for the ticker.

| Query | Required | Notes |
|---|---|---|
| `ticker` | yes | |

```bash
curl "http://localhost:8000/api/v1/prices/latest?ticker=btc_usd"
```

```json
{"ticker":"btc_usd","price":"59678.56","timestamp":1796173619}
```

If the ticker has no data yet, it returns `404 {"detail": "No prices for btc_usd"}`.

### `GET /prices`

Returns every stored price for the ticker, newest first, one page at a time.

| Query | Required | Default | Notes |
|---|---|---|---|
| `ticker` | yes | | |
| `limit` | no | `50` | 1 to 500 |
| `offset` | no | `0` | 0 or more |

```bash
curl "http://localhost:8000/api/v1/prices?ticker=eth_usd&limit=2"
```

```json
{
  "items": [
    {"ticker": "eth_usd", "price": "1660.27", "timestamp": 1796173619},
    {"ticker": "eth_usd", "price": "1662.22", "timestamp": 1796173559}
  ],
  "total": 134,
  "limit": 2,
  "offset": 0
}
```

`total` counts all matching rows, not only the rows on this page.

### `GET /prices/by-date`

Returns the ticker's prices with `from <= timestamp <= to`, newest first. It takes the same `ticker`, `limit` and `offset` as `GET /prices`, plus two bounds:

| Query | Required | Notes |
|---|---|---|
| `from` | at least one of `from` and `to` | Inclusive lower bound |
| `to` | | Inclusive upper bound. Must not be earlier than `from`. |

Each bound takes either of two forms:

- **A UNIX timestamp in seconds**, such as `1796083200`.
- **An ISO 8601 datetime with a timezone**, such as `2026-12-01T00:00:00Z`.

```bash
# The last hour (bash)
curl "http://localhost:8000/api/v1/prices/by-date?ticker=btc_usd&from=$(( $(date +%s) - 3600 ))"

# One UTC day
curl "http://localhost:8000/api/v1/prices/by-date?ticker=btc_usd&from=2026-12-01T00:00:00Z&to=2026-12-01T23:59:59Z"
```

The response has the same shape as `GET /prices`.

Bounds with fractions of a second are rounded inward: `from` up and `to` down. A range never includes a row outside it.

### Errors

The API returns FastAPI's standard error bodies.

| Status | When | Body |
|---|---|---|
| `404` | `/latest` for a ticker with no data | `{"detail": "No prices for <ticker>"}` |
| `404` | Unknown path | `{"detail": "Not Found"}` |
| `422` | Unknown ticker, `limit` or `offset` out of range, `from` later than `to`, no bound on `/by-date`, a datetime without a timezone | `{"detail": [{"type", "loc", "msg", "input", ...}]}` |
| `500` | Unexpected server error | Plain text. uvicorn logs the traceback. |

For example, an unknown ticker:

```json
{
  "detail": [{
    "type": "enum",
    "loc": ["query", "ticker"],
    "msg": "Input should be 'btc_usd' or 'eth_usd'",
    "input": "xxx",
    "ctx": {"expected": "'btc_usd' or 'eth_usd'"}
  }]
}
```

A field error has `loc: ["query", "<field>"]`. A cross-field error, such as `from > to` or a missing bound, has `loc: ["query"]`.

---

## Tests

```bash
docker compose build backend
docker compose run --rm backend python -m pytest tests
```

This command also starts `postgres` and `redis`, because the integration tests need Postgres. To run only the unit tests, without starting any other container:

```bash
docker compose run --rm --no-deps backend python -m pytest tests/unit
```

| Folder | Covers | Needs |
|---|---|---|
| `tests/unit/` | Deribit payload parser, Deribit client, services, schemas, API routes | Nothing outside the process |
| `tests/integration/` | `PriceRepository` against real Postgres | The `postgres` container |

- **Deribit is never called.** The client tests serve recorded payloads from `tests/fixtures/deribit/` through a local `aiohttp` test server. They also cover HTTP 400/429/500/502/503 responses, non-JSON bodies and timeouts.
- **Integration tests use a separate database.** It is named `<POSTGRES_DB>_test` and lives in the same Postgres container. The first run creates it, and its schema is rebuilt at the start of every run.
- **Your dev data is never touched.** Each test runs in a transaction that is rolled back.

---

## Project layout

```text
.
├── docker-compose.yml          postgres, redis, backend
├── .env.example                every setting, with dummy values
└── backend/
    ├── Dockerfile
    ├── requirements.txt        pinned runtime dependencies
    ├── alembic.ini             no DB URL; env.py reads it from settings
    ├── migrations/             async Alembic env and versions
    ├── app/
    │   ├── main.py             FastAPI app, lifespan, router mount
    │   ├── core/               settings, Ticker enum, domain errors, logging
    │   ├── db/                 declarative Base, API and worker engines
    │   ├── models/             Price ORM model
    │   ├── schemas/            Pydantic request and response models
    │   ├── repositories/       PriceRepository, the only code that builds queries
    │   ├── services/           PriceService (reads), PriceFetchService (fetch and store)
    │   ├── clients/exchanges/  IndexPriceClient ABC, DeribitClient, IndexPrice DTO
    │   ├── tasks/              Celery app, beat schedule, fetch task
    │   └── api/                dependencies and the v1 prices router
    └── tests/
        ├── unit/
        ├── integration/
        └── fixtures/deribit/   recorded Deribit responses
```

---

## Design decisions

### Architecture

```text
Celery beat ──every minute, 1 message per ticker──▶ Redis ──▶ Celery worker
                                                                │ asyncio.run()
                                                                ▼
                                         PriceFetchService ── DeribitClient (aiohttp) ──▶ Deribit
                                                  │
                                                  ▼
FastAPI /api/v1/prices* ── PriceService ── PriceRepository (AsyncSession) ── PostgreSQL
```

The code is layered, and each layer has one job:

| Layer | Knows about | Doesn't know about |
|---|---|---|
| Router (`api/`) | HTTP: query parsing, status codes | SQL, Deribit |
| Service (`services/`) | Business rules, transactions | HTTP |
| Repository (`repositories/`) | SQL | HTTP, Deribit |
| Client (`clients/exchanges/`) | Deribit's wire format and errors | The database |

Services depend on abstractions passed to their constructors: the `IndexPriceClient` ABC for the exchange, and small `Protocol`s for the repository and the session. Tests swap in fakes without patching anything.

### Process layout

**The API, the Celery worker and beat run in one container.** The worker runs in the background with beat embedded (`worker -B`), and uvicorn is the main process.

**Migrations run on container start.** `alembic upgrade head` runs before Celery and uvicorn, under `set -e`.

### Fetching

**One async code path.** The Celery task is a thin sync wrapper that calls `asyncio.run()` on one coroutine. The API and the worker share the same async repository, models and DTOs. Every `asyncio.run()` starts a new event loop, and asyncpg connections can't move between loops. So the worker uses its own engine with `NullPool`, separate from the API's pooled engine. The aiohttp session is also created inside the coroutine.

**One task per ticker, every minute.** Beat sends `prices.fetch_index_price` once per `Ticker` member on `crontab()`, which fires at the start of each minute.

- **Why:** if one ticker fails, it doesn't block or retry the other.

**Stale fetches expire.** Each scheduled message has `expires=55` seconds (`FETCH_EXPIRES_SECONDS`).

- **Why:** a worker that falls behind drops old fetches instead of running a backlog late. At most one fetch per ticker is ever pending.

**Only temporary failures are retried.** The error classes form a hierarchy:

```text
ExternalServiceError          exchange 4xx, JSON-RPC error, bad payload    not retried
└── ExchangeUnavailableError  timeout, network error, HTTP 5xx             retried
    └── RateLimitedError      HTTP 429 or JSON-RPC code 10028              retried
```

- **How:** the task sets `autoretry_for=(ExchangeUnavailableError,)` with exponential backoff and jitter, at most 3 retries and at most 20 seconds between attempts. `soft_time_limit=45` stops a hung attempt after 45 seconds.
- **Why:** a 4xx or a malformed payload won't fix itself on retry, and the next scheduled fetch is only a minute away.

**No Celery `rate_limit`.** We send 2 requests per minute, and Deribit allows about 20 per second for public endpoints. A 429 is still retried with backoff.

### Exchange client

**The timestamp comes from Deribit's `usOut`.** `public/get_index_price` returns `{index_price, estimated_delivery_price}` with no timestamp of its own. The response envelope has `usOut`, the server's response time in microseconds, and we store `usOut // 1_000_000`.

**Prices never pass through a float.** The JSON body is decoded with `json.loads(..., parse_float=Decimal)`. The DTO is a strict, frozen Pydantic model, so a `float`, `bool` or `str` price is rejected instead of coerced.

**No exchange registry yet.** Only one exchange exists. A registry (exchange → adapter class) will be added with the second one, not before. To add an exchange, write a new `IndexPriceClient` subclass. The services don't change.

### Storage

Table `prices`:

| Column | Type | Notes |
|---|---|---|
| `id` | `UUID` PK | `gen_random_uuid()`, built into Postgres 13+. The insert needs no Python-side value. |
| `ticker` | `VARCHAR(16)` | A `Ticker` value |
| `price` | `NUMERIC(28, 10)` | Exact decimal, never `FLOAT` |
| `timestamp` | `BIGINT` | UNIX seconds, UTC |
| `created_at` | `TIMESTAMPTZ` | `now()` |

- **One index serves every query.** The unique constraint on `(ticker, timestamp)` also covers filtering by ticker, range scans on `timestamp` and `ORDER BY timestamp DESC`.
- **Tickers live in one `StrEnum`.** It drives the beat schedule, the API's `ticker` parameter and the Deribit `index_name`. Adding a ticker means adding one enum member, with no migration.
- **Schema changes go through Alembic only.** `migrations/env.py` uses the async engine and reads the URL from settings, so `alembic.ini` holds no credentials. A naming convention on `Base.metadata` keeps constraint names stable across migrations.

### API

**Date filtering is a range** with optional, inclusive `from` and `to` bounds, and at least one bound is required.

- **Formats:** a bound can be an ISO 8601 datetime with a timezone, or a UNIX timestamp. A datetime without a timezone is rejected.

**Every list is paginated.** Lists use `limit` (default 50, max 500) and `offset`, and return `total`, so a client never pulls the whole table by accident.

**Prices go out as strings without trailing zeros.** The API returns `"60500.75"`, the value Deribit sent.

- **Why:** a JSON float can't represent every decimal exactly.

### Configuration

All settings live in one `pydantic-settings` class (`app/core/config.py`) and are read from the environment or `.env`.

### Testing

- **Deribit is never called.** The client is tested against recorded payloads served by a local aiohttp server. A test that depends on a live exchange is slow and flaky.
- **Services are tested with fakes.** They receive their dependencies through the constructor, so unit tests pass fakes with no database and no network.
- **API tests use the real service over a fake reader.** This covers routing, validation, serialization and the error bodies without a database.
- **The repository is tested against real Postgres.** It runs against `<db>_test` in the existing container, so there is no extra service and no extra setting. The test URL is derived from `DATABASE_URL`, and the database name always ends in `_test`, so the tests can't reach dev data.
  - **Schema:** built with `Base.metadata.create_all` rather than Alembic, because `migrations/env.py` always reads the dev URL from settings. The migrations still run on every `backend` start.
  - **Isolation:** each test runs in a transaction that is rolled back.