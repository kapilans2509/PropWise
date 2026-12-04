# PropWise

An operations app for Indian real estate brokers. WhatsApp enquiries are read, qualified and matched against the agency's own inventory, and a reply is drafted. A broker approves, edits or rejects every reply before it is sent.

**Status: working prototype.** WhatsApp runs in a clearly labelled simulation mode until Meta credentials are added, and the AI agents run on deterministic rules until an Anthropic or Gemini key is added. See [What is live](#what-is-live).

## Run it locally (Windows, PowerShell)

Backend (Python 3.11):

```powershell
cd "F:\Real Estate agent\PropWise\backend"
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m app.seed
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

Frontend (Node 20+), in a second terminal:

```powershell
cd "F:\Real Estate agent\PropWise\frontend"
npm install
npm run dev
```

Open http://localhost:5173. Sign in with the local demo account set in `.env.example` (`DEMO_ADMIN_EMAIL` / `DEMO_ADMIN_PASSWORD`), or delete `backend/data/propwise.db`, skip the seed, and use **Set up the agency** to create your own admin.

API docs: http://localhost:8000/docs

Tests and evaluation:

```powershell
cd "F:\Real Estate agent\PropWise\backend"
.venv\Scripts\python -m pytest -q
.venv\Scripts\python ..\evaluations\run_eval.py holdout.json
```

Docker (Postgres + API + web on http://localhost:8080): `copy .env.example .env`, set `JWT_SECRET`, then `docker compose up --build`. See [docs/SETUP.md](docs/SETUP.md).

## The workflow

1. A customer messages the WhatsApp number (or you simulate one in **Conversations**).
2. The webhook is signature-checked and de-duplicated, the message is stored, and the lead is found or created by phone number.
3. **Lead Intelligence** extracts requirements: location, budget in lakh or crore, BHK, buy or rent, amenities, timeline.
4. **Lead Qualification** assigns new, qualified, high intent, follow-up or not suitable, with the reasons.
5. **Property Matching** ranks available listings from the database, with a score and reasons for each.
6. **WhatsApp Response** drafts a reply that names only matched listings, and a check rejects any price or promise the data doesn't support.
7. The draft waits in **Approvals**. Nothing is sent until a broker approves it; edits are kept.
8. On approval the message goes out through the Meta Cloud API (or is recorded as *simulated*). Delivery status changes only when Meta's status webhook confirms it.

## What is live

| Part | State |
|---|---|
| Leads, inventory, notes, follow-ups, site visits, documents, analytics, audit log | Working, persisted in SQLite (or Postgres via `DATABASE_URL`) |
| Webhook verify, signature check, de-duplication, status updates | Working and tested with Meta-shaped payloads; not yet tested against Meta itself |
| Sending through Meta Cloud API | Code complete, with retries; **simulation mode** until `WHATSAPP_ACCESS_TOKEN` and `WHATSAPP_PHONE_NUMBER_ID` are set |
| AI extraction and drafting with an LLM | Code complete for Anthropic and Gemini; **rules mode** until a key is set |
| Google Calendar | Code complete; **local calendar** until OAuth credentials are set |

More: [Architecture](docs/ARCHITECTURE.md), [Setup and deployment](docs/SETUP.md), [Integrations](docs/INTEGRATIONS.md), [Troubleshooting](docs/TROUBLESHOOTING.md), [User guide](docs/USER_GUIDE.md), [Evaluation](evaluations/README.md).
