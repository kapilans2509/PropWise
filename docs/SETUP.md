# Setup and deployment

## Customer onboarding checklist

1. **Account.** Open the app and choose *Set up the agency*. The first account becomes the admin.
2. **Business.** In Settings, enter the agency name, the cities served (leads elsewhere are marked not suitable), RERA number and the reply sign-off.
3. **Team.** In Settings, add each broker with a temporary password.
4. **Inventory.** In Settings, import a CSV (see `scripts/sample_properties.csv`). Bad rows are reported by row number and the rest are imported. Remove demo data before go-live (below).
5. **WhatsApp.** Follow [INTEGRATIONS.md](INTEGRATIONS.md). Until then the banner says *Simulation mode*.
6. **AI key** (optional). Set `ANTHROPIC_API_KEY` or `GEMINI_API_KEY`. Without one, rules mode is used.

The Settings checklist reflects the real configuration, so use it to confirm each step.

## Environment

Copy `.env.example` to `.env` in `PropWise/` (the backend reads `PropWise/.env` and `backend/.env`). In production you must set `APP_ENV=production` and a random `JWT_SECRET`; the API refuses to start with the default secret.

## Docker Compose (Postgres)

```powershell
cd "F:\Real Estate agent\PropWise"
copy .env.example .env   # then edit JWT_SECRET, keys
docker compose up --build -d
```

* Web and API: http://localhost:8080 (nginx serves the build and proxies `/api`, including the webhook, to the backend). The backend port is deliberately not published, because it trusts nginx's forwarded client IP for rate limiting.
* Tables are created on first start. To load demo data: `docker compose exec backend python -m app.seed`

Note: the compose file was written for this handover but has **not been run** on this machine (Docker is not installed here). The backend has only been run against SQLite; Postgres is supported through SQLAlchemy and `psycopg`, and is untested.

## Going to production

* Put the web container behind HTTPS (Meta requires an HTTPS webhook URL).
* Use managed Postgres, set `DATABASE_URL`, and take backups.
* Run one API worker, or move the rate limiter to Redis before running several.
* Remove demo data: delete rows where `is_demo = true` in `leads` and `properties`, or start from an empty database without running the seed.
* Mount `UPLOAD_DIR` on persistent storage. Uploaded documents are private; do not serve that folder directly.
* Add Alembic migrations before the first schema change after go-live (tables are created with `create_all` today).
