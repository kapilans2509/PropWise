from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.agents.trace import new_trace_id
from app.core.database import get_db
from app.core.security import current_user
from app.models import AgentExecution, Conversation, Lead
from app.schemas import GenerateIn, MatchIn, QualifyIn
from app.services import pipeline
from app.services.common import audit, get_lead, visible_leads

router = APIRouter(prefix="/api/agents", tags=["agents"])


@router.post("/qualify")
def qualify(body: QualifyIn, db: Session = Depends(get_db), user=Depends(current_user)):
    """With a message: extract requirements from it (and merge into the lead if lead_id is given), then qualify."""
    if not body.lead_id and not body.message:
        raise HTTPException(422, "Provide lead_id, message, or both")
    trace = new_trace_id()
    if not body.lead_id:  # dry run on a message, nothing persisted except the trace
        from app.agents import qualification
        req = pipeline.extract(db, body.message, None, None, trace)
        q = qualification.qualify(req, body.message)
        return {"requirements": req.model_dump(), "qualification": q.model_dump(), "trace_id": trace}
    lead = get_lead(db, body.lead_id, user)
    changed = []
    if body.message:
        changed = pipeline.merge_into_lead(lead, pipeline.extract(db, body.message, lead.phone, lead.id, trace))
    q = pipeline.qualify_lead(db, lead, body.message or "", trace)
    audit(db, user, "agent.qualify", "lead", lead.id, status=q.status)
    return {"requirements": pipeline.requirements_of(lead).model_dump(), "qualification": q.model_dump(),
            "changed_fields": changed, "trace_id": trace}


@router.post("/match")
def match(body: MatchIn, db: Session = Depends(get_db), user=Depends(current_user)):
    lead = get_lead(db, body.lead_id, user)
    results = pipeline.match_lead(db, lead, body.limit, new_trace_id())
    return {"lead_id": lead.id, "matches": [m.model_dump() for m in results]}


@router.post("/generate-response")
def generate(body: GenerateIn, db: Session = Depends(get_db), user=Depends(current_user)):
    lead = get_lead(db, body.lead_id, user)
    trace = new_trace_id()
    conv = db.query(Conversation).filter_by(lead_id=lead.id).first()
    last_in = next((m.body for m in reversed(conv.messages) if m.direction == "in"), "") if conv else ""
    q = pipeline.qualify_lead(db, lead, last_in, trace)
    matches = pipeline.match_lead(db, lead, 5, trace)
    approval = pipeline.draft_for_lead(db, lead, q, matches, last_in, trace)
    if not body.create_approval:
        db.delete(approval)
        return {"draft": approval.draft, "qualification": q.model_dump(), "trace_id": trace}
    audit(db, user, "agent.draft", "approval", approval.id, lead_id=lead.id)
    return {"approval_id": approval.id, "draft": approval.draft, "qualification": q.model_dump(), "trace_id": trace}


@router.get("/executions")
def executions(lead_id: int | None = None, trace_id: str | None = None, limit: int = 100,
               db: Session = Depends(get_db), user=Depends(current_user)):
    q = db.query(AgentExecution)
    if user.role != "admin":  # runs carry names and phone numbers: brokers see only runs on leads they can open
        q = q.filter(AgentExecution.lead_id.in_(visible_leads(db.query(Lead.id), user)))
    if lead_id:
        get_lead(db, lead_id, user)
        q = q.filter_by(lead_id=lead_id)
    if trace_id:
        q = q.filter_by(trace_id=trace_id)
    rows = q.order_by(AgentExecution.created_at.desc()).limit(min(limit, 500)).all()
    return [{"id": r.id, "agent": r.agent, "lead_id": r.lead_id, "trace_id": r.trace_id, "status": r.status,
             "provider": r.provider, "latency_ms": r.latency_ms, "input_tokens": r.input_tokens,
             "output_tokens": r.output_tokens, "error": r.error, "output": r.output, "created_at": r.created_at} for r in rows]
