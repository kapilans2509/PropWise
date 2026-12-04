import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import agents, approvals, auth, documents, followups, leads, properties, reports, whatsapp
from app.core.config import get_settings
from app.core.database import init_db
from app.core.logging import log, setup_logging
from app.core.ratelimit import RateLimitMiddleware

setup_logging()
logger = logging.getLogger("propwise")
settings = get_settings()

if settings.app_env == "production" and settings.jwt_secret.startswith("dev-only"):
    raise RuntimeError("Set JWT_SECRET before running in production")
if settings.whatsapp_live and not settings.whatsapp_app_secret:
    logger.warning("WHATSAPP_APP_SECRET is not set: every incoming webhook will be rejected until it is")

@asynccontextmanager
async def lifespan(_):
    init_db()
    yield


app = FastAPI(title="PropWise API", version="0.1.0", lifespan=lifespan)
app.add_middleware(RateLimitMiddleware, per_minute=settings.rate_limit_per_minute)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
                   allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def request_log(request: Request, call_next):
    rid = uuid.uuid4().hex[:12]
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("unhandled error", extra={"extra_fields": {"request_id": rid, "path": request.url.path}})
        response = JSONResponse({"detail": "Internal server error", "request_id": rid}, status_code=500)
    response.headers["X-Request-ID"] = rid
    log(logger, "request", request_id=rid, method=request.method, path=request.url.path,
        status=response.status_code, ms=round((time.perf_counter() - start) * 1000, 1))
    return response


for r in (auth.router, auth.users, leads.router, properties.router, agents.router, whatsapp.router, approvals.router,
          documents.router, followups.router, reports.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    return {"ok": True, "whatsapp": "live" if settings.whatsapp_live else "simulation", "llm": settings.active_llm}
