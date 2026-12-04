"""Every agent call is recorded as an AgentExecution row: input, output, provider, latency, tokens, errors.

This is the observability layer (the in-app equivalent of a Langfuse trace). Rows sharing a
trace_id belong to one pipeline run.
"""

import logging
import time
import uuid
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.logging import log
from app.models import AgentExecution

logger = logging.getLogger("propwise.agents")


def new_trace_id() -> str:
    return uuid.uuid4().hex[:16]


def _dump(v: Any):
    if isinstance(v, BaseModel):
        return v.model_dump()
    if isinstance(v, list):
        return {"items": [_dump(x) for x in v]}
    return v if isinstance(v, dict) else {"value": v}


def run_agent(db: Session, agent: str, fn: Callable[[], tuple[Any, dict]], *, lead_id=None, trace_id=None, input=None):
    """fn returns (output, meta) where meta may hold provider/input_tokens/output_tokens/status."""
    start = time.perf_counter()
    row = AgentExecution(agent=agent, lead_id=lead_id, trace_id=trace_id, input=input or {})
    try:
        output, meta = fn()
        row.output = _dump(output)
        row.provider = meta.get("provider", "rules")
        row.status = meta.get("status", "ok")
        row.error = meta.get("error")
        row.input_tokens = meta.get("input_tokens")
        row.output_tokens = meta.get("output_tokens")
        return output
    except Exception as exc:
        row.status, row.error = "error", f"{type(exc).__name__}: {exc}"
        raise
    finally:
        row.latency_ms = int((time.perf_counter() - start) * 1000)
        db.add(row)
        db.flush()
        log(logger, "agent_run", agent=agent, status=row.status, provider=row.provider,
            latency_ms=row.latency_ms, trace_id=trace_id, lead_id=lead_id)
