# ProcureAI

An AI procurement assistant for shopkeepers and small businesses. The user enters a product list (English, Hindi or Hinglish). The system understands the items, the user confirms them, and then the system searches Google for suppliers and returns a ranked list with price, availability, delivery terms and contact details. The user places the order themselves. The system never orders anything or sends any message on its own.

## Features

1. **Extract**: turns free text into structured items (name, quantity, unit, brand, variety or size, category).
2. **Confirm**: the user reviews and edits the items before any search is spent.
3. **Search**: category-aware queries (packed, loose, industrial) through Serper (Google).
4. **Price**: a regex pass first, then a Groq pass, converts listings into price per kg, litre or piece. Implausible prices are removed as outliers.
5. **Enrich**: reads small seller pages (only where robots.txt allows) for stock, minimum order, delivery terms, phone and email. A phone number or email is shown only if it literally appears on the page.
6. **Rank**: each supplier gets a score and a confidence label: **Listed price**, **Indicative** or **Get quote**. Mandi rates are shown only as a reference, never as a supplier price.
7. **Quote buttons**: WhatsApp, email and "Copy message". The user sends the message.
8. **Feedback**: "Wrong price", "Wrong product", "Not in my city" and "Good result" on every supplier row.
9. **Usage controls**: login rate limiting, daily job limit, active-job limit, monthly token and search caps, and per-job cost tracking.
10. **Caching**: search results are cached for 12 hours and supplier pages for 24 hours.

## Tech stack

| Area | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic |
| AI and search | Groq (LLM), Serper (Google search) |
| Database | PostgreSQL (Neon) |
| Queue and cache | Redis, RQ worker |
| Auth | argon2 password hashing, JWT |
| Frontend | Next.js (App Router), TypeScript, Tailwind CSS |
| Tooling | uv, Docker Compose |

## Project structure

```
procure-ai/
├── src/procure_ai/
│   ├── main.py             # FastAPI app, CORS, logging, security headers
│   ├── config.py           # settings loaded from .env
│   ├── db.py               # database engine and session
│   ├── security.py         # password hashing and JWT
│   ├── deps.py             # current user and DB session dependencies
│   ├── rate_limit.py       # Redis rate limiter
│   ├── cache.py            # Redis cache
│   ├── usage.py            # per-job cost tracking
│   ├── task_queue.py       # RQ queue
│   ├── worker.py           # job worker (runs in Docker)
│   ├── agents/             # extractor.py
│   ├── api/                # auth, jobs, usage, feedback routes
│   ├── models/             # db_models.py, schemas.py
│   ├── services/           # search, filtering, pricing, llm_price, ranking,
│   │                       # enrich, research, jobs, quota, units
│   ├── eval_lists.py       # quality check on real product lists
│   └── feedback_report.py  # prints user feedback
├── migrations/             # Alembic migrations
├── eval/cases.json         # real test lists (results.csv is git-ignored)
├── web/                    # Next.js frontend
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
└── uv.lock
```

## Requirements

- Python 3.12
- [uv](https://docs.astral.sh/uv/)
- Node.js 20 or newer
- Docker Desktop
- A Groq API key, a Serper API key and a Neon (PostgreSQL) database

## Setup

### 1. Environment variables

Create `.env` in the project root. Do not use quotes or spaces around `=`. Never commit this file.

```
GROQ_API_KEY=
SERPER_API_KEY=
DATABASE_URL=
JWT_SECRET=
```

- `DATABASE_URL`: the Neon connection string. A leading `postgresql://` is converted to `postgresql+psycopg://` automatically.
- `JWT_SECRET`: at least 32 characters. Generate one with:
  ```bash
  uv run python -c "import secrets; print(secrets.token_urlsafe(48))"
  ```

Optional settings (defaults in `config.py`):

| Variable | Default | Meaning |
|---|---|---|
| `GROQ_MODEL` | `llama-3.3-70b-versatile` | Groq model ID. Models are renamed often, so list the current ones with `uv run python -m procure_ai.list_models` |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection |
| `MAX_JOBS_PER_DAY` | 20 | Jobs per user per day |
| `MAX_ACTIVE_JOBS` | 3 | Queued plus running jobs per user |
| `MONTHLY_TOKEN_CAP` | 3000000 | Groq tokens per user per 30 days |
| `MONTHLY_SERPER_CAP` | 1500 | Serper calls per user per 30 days |
| `SEARCH_CACHE_HOURS` | 12 | Search cache lifetime (0 turns it off) |
| `PAGE_CACHE_HOURS` | 24 | Supplier page cache lifetime |
| `CORS_ORIGINS` | `http://localhost:3000` | Allowed frontend origins, comma-separated |
| `ENVIRONMENT` | `development` | Set to `production` when deployed (disables API docs, adds HSTS) |

### 2. Install and migrate

```bash
uv sync
uv run alembic upgrade head
```

### 3. Frontend

```bash
cd web
npm install
```

Create `web/.env.local`:

```
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
```

## Running locally

Three things must be running.

```bash
# 1. Redis and the worker (from the project root)
docker compose up -d --build

# 2. The API (from the project root)
uv run uvicorn procure_ai.main:app --reload

# 3. The frontend
cd web
npm run dev
```

Open `http://localhost:3000` (use `localhost`, not `127.0.0.1`, because of CORS). API docs are at `http://127.0.0.1:8000/docs` in development.

**Important:** the worker runs a copy of the code made when the image was built. After changing backend code, run `docker compose up -d --build` again.

## How a job works

1. `POST /extract` reads the pasted list and returns items for review.
2. The user edits and confirms the items, then the frontend calls `POST /jobs`.
3. The API checks limits, saves the job and puts it on the Redis queue.
4. The worker picks it up, searches, prices, enriches and ranks, then saves the report in PostgreSQL.
5. The frontend polls `GET /jobs/{id}` until the status is `done` or `failed`.

## API overview

| Method and path | Purpose |
|---|---|
| `POST /auth/signup`, `POST /auth/login`, `GET /auth/me` | Accounts and login |
| `POST /extract` | Extract items from text (login required) |
| `POST /jobs`, `GET /jobs`, `GET /jobs/{id}` | Create, list and read research jobs |
| `GET /usage` | Usage over the last 30 days |
| `POST /feedback` | Report a problem with a result |
| `GET /health` | Health check |

## Quality evaluation

1. Put real product lists in `eval/cases.json`:
   ```json
   [{"city": "Jaipur", "text": "50 kg aloo pukhraj"}]
   ```
2. Run it (start with a few cases):
   ```bash
   uv run python -m procure_ai.eval_lists 3
   uv run python -m procure_ai.eval_lists
   ```
3. Open `eval/results.csv`, fill in the two `REVIEW_` columns, and use the findings to improve the filtering and price rules.
4. See what users reported:
   ```bash
   uv run python -m procure_ai.feedback_report
   ```

## Database migrations

After changing a model, create the migration **once**, check the generated file, then apply it:

```bash
uv run alembic revision --autogenerate -m "describe the change"
uv run alembic upgrade head
```

Never delete a migration file that has already been applied.

## Security notes

- Passwords are hashed with argon2. Login returns a JWT that expires after 60 minutes.
- Every job and feedback record belongs to a user. Other users receive a 404.
- Login and signup are rate limited using Redis.
- Search results, page text and user input are treated as untrusted data in every LLM prompt.
- Phone numbers and emails are shown only if they are found in the page text.
- Secrets live only in `.env`, which is git-ignored and excluded from the Docker image.
- The system only suggests. It never places orders or sends messages.

## Known limitations

- Prices come from public listings and search snippets. They are indicative, not firm quotes. Many wholesalers publish no price, which is why "Get quote" exists.
- Marketplaces that block bots (Amazon, Flipkart, IndiaMART, Hyperpure and similar) are shown as links only.
- The city filter uses a fixed list of other cities, so it is not complete.
- The frontend stores the login token in `localStorage`. Move to an httpOnly cookie before public launch.
- Behind a proxy, the client IP for rate limiting must be read from a trusted `X-Forwarded-For` header.
- Redis in `docker-compose.yml` has no password. Use a password in production.

## Roadmap

- Improve accuracy from evaluation results and user feedback
- Admin dashboard (users, jobs, costs, failures)
- Billing and plans
- Production deployment (HTTPS, managed services, CI)
- Privacy policy, terms and DPDP compliance