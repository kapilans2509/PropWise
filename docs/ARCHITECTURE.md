# Architecture

```
WhatsApp Cloud API ──webhook──▶ /api/whatsapp/webhook ─┐
Broker UI (React) ───REST────▶ FastAPI routers         │
                                   │                   ▼
                                   ▼          services/pipeline.py
                             SQLAlchemy ◀──── extract ▶ qualify ▶ match ▶ draft ▶ ApprovalRequest
                             (SQLite/Postgres)                                          │
                                                       broker approves ◀────────────────┘
                                                              │
                                        integrations/whatsapp.py send_text (or simulated)
```

## Backend (`backend/app`)

| Folder | Holds |
|---|---|
| `core/` | settings from env, DB engine and per-request transaction, JWT auth and roles, JSON logging, rate limiter |
| `models/` | all tables: users, agency, leads, notes, properties, conversations, messages, webhook_events, agent_executions, property_matches, approval_requests, documents, document_chunks, follow_ups, site_visits, audit_logs |
| `schemas/` | Pydantic request and response models, and the agent contracts (`LeadRequirements`, `Qualification`, `MatchResult`) |
| `agents/` | one module per agent, pure functions with defined inputs and outputs; `llm.py` (HTTP client for Anthropic and Gemini); `trace.py` (records every run) |
| `services/` | `pipeline.py` chains the agents; `common.py` holds audit and access rules |
| `integrations/` | Meta WhatsApp Cloud API, Google Calendar |
| `api/` | REST routers |

### Agents

| Agent | Input | Output | Notes |
|---|---|---|---|
| Lead Intelligence | message text, sender phone | `LeadRequirements` | Rules parser (lakh/crore, BHK, a list of localities, Hinglish buy and rent words). With an LLM, its values are kept only if they can be found in the message text. |
| Lead Qualification | requirements, message, served cities, cheapest comparable price | status, reasons, missing fields | Deterministic by design, so a broker can audit every status. |
| Property Matching | requirements, available properties | ranked `MatchResult` list | Hard filters: availability, sale vs rent, city, type, more than 20% over budget. Weighted score over the criteria the customer actually stated. Minimum score 60. |
| WhatsApp Response | requirements, qualification, matches | draft text | LLM draft must pass `unsupported_claims` (prices and property IDs must come from the matches; no promises of discounts, legal clearance or returns), else the template is used. |
| Document Intelligence | question, document chunks | answer, citations, missing info | BM25 retrieval; answers come only from retrieved excerpts; legal and title questions always carry the "not a legal verification" note. |
| Follow-up Assistant | lead, current matches | draft text into Approvals | Same approval gate as replies. |
| Reporting Assistant | stored rows | figures and plain-language summary | Every figure is a query; the summary only restates computed figures. |

### Why no LangGraph

The pipeline is linear, and its only pause (human approval) spans HTTP requests and days, so it is stored as an `ApprovalRequest` row rather than as a checkpointed graph. Each step is a plain function traced as an `AgentExecution` row under one `trace_id`. LangGraph would earn its place if the agent starts branching on tool calls, for example booking a visit inside the conversation.

### Observability

* Every agent run is an `agent_executions` row: agent, provider (`rules`, `anthropic`, `gemini`), status (`ok`, `fallback`, `error`), latency, input and output tokens, error, and trace id. **Analytics, Agent runs** summarises them. `GET /api/agents/executions?trace_id=...` returns one pipeline run.
* Request logs are JSON on stdout with request id, path, status and duration. Phone numbers and message bodies are kept out of logs on purpose.
* `audit_logs` records who did what: logins, lead and property changes, approvals with whether the text was edited, document access.

### Security

* JWT bearer auth. The first account registered is the agency admin; after that only admins add brokers.
* Brokers see their own leads plus the unassigned pool; admins see all. Ownership documents download only for admins and the uploader.
* Webhook: `X-Hub-Signature-256` HMAC with the app secret (constant-time compare), refused in production if the secret is missing, and a verify token for the subscription handshake.
* Duplicate webhook deliveries: `webhook_events.dedupe_key` is unique and inserted in a savepoint before any processing.
* Uploads: extension allow-list, magic-byte check, size cap, random file name on disk, served only through the authenticated API.
* Rate limit per client IP (in-process; see limitations). Pydantic validation on every input. One transaction per request, rolled back on error.
