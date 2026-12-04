from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.agents import response
from app.agents.trace import new_trace_id, run_agent
from app.core.database import get_db
from app.core.security import current_user
from app.integrations import calendar
from app.models import ApprovalRequest, FollowUp, Lead, Property, SiteVisit
from app.schemas import FollowUpIn, FollowUpOut, SiteVisitIn, SiteVisitOut, SiteVisitUpdate
from app.services import pipeline
from app.services.common import audit, get_lead, get_or_404, visible_leads

router = APIRouter(prefix="/api", tags=["follow-ups"])


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


@router.get("/follow-ups", response_model=list[FollowUpOut])
def list_follow_ups(status: str = "pending", db: Session = Depends(get_db), user=Depends(current_user)):
    q = db.query(FollowUp).filter(FollowUp.lead_id.in_(visible_leads(db.query(Lead.id), user)))
    if status != "all":
        q = q.filter(FollowUp.status == status)
    return [FollowUpOut.model_validate(f).model_copy(update={"lead_name": f.lead.name or f.lead.phone})
            for f in q.order_by(FollowUp.due_at)]


@router.post("/follow-ups", response_model=FollowUpOut, status_code=201)
def create_follow_up(body: FollowUpIn, db: Session = Depends(get_db), user=Depends(current_user)):
    lead = get_lead(db, body.lead_id, user)
    due = _aware(body.due_at)
    # duplicate guard: one pending reminder per lead within the same 24 hours
    clash = db.query(FollowUp).filter(FollowUp.lead_id == lead.id, FollowUp.status == "pending",
                                      FollowUp.due_at > due - timedelta(hours=12), FollowUp.due_at < due + timedelta(hours=12)).first()
    if clash:
        raise HTTPException(409, f"A pending follow-up already exists for this lead at {clash.due_at:%d %b %H:%M}")
    f = FollowUp(lead_id=lead.id, due_at=due, note=body.note, created_by_id=user.id)
    db.add(f)
    db.flush()
    audit(db, user, "followup.create", "follow_up", f.id, lead_id=lead.id)
    return FollowUpOut.model_validate(f).model_copy(update={"lead_name": lead.name or lead.phone})


@router.post("/follow-ups/{fid}/complete", response_model=FollowUpOut)
def complete(fid: int, db: Session = Depends(get_db), user=Depends(current_user)):
    f = get_or_404(db, FollowUp, fid, "Follow-up")
    get_lead(db, f.lead_id, user)
    if f.status != "pending":
        raise HTTPException(409, f"Follow-up already {f.status}")
    f.status, f.completed_at = "done", datetime.now(timezone.utc)
    audit(db, user, "followup.complete", "follow_up", f.id)
    return FollowUpOut.model_validate(f).model_copy(update={"lead_name": f.lead.name})


@router.post("/follow-ups/{fid}/draft")
def draft(fid: int, db: Session = Depends(get_db), user=Depends(current_user)):
    """Follow-up Assistant: drafts a personalised nudge into the approval queue (never sends)."""
    f = get_or_404(db, FollowUp, fid, "Follow-up")
    lead = get_lead(db, f.lead_id, user)
    trace = new_trace_id()
    matches = pipeline.match_lead(db, lead, 3, trace)
    a = pipeline.agency(db)
    text = run_agent(db, "follow_up_assistant",
                     lambda: (response.draft_follow_up(lead.name, pipeline.requirements_of(lead), matches, f.note,
                                                       a.reply_signature if a else None), {}),
                     lead_id=lead.id, trace_id=trace, input={"follow_up_id": f.id})
    approval = ApprovalRequest(lead_id=lead.id, kind="follow_up", draft=text, context={"follow_up_id": f.id, "trace_id": trace})
    db.add(approval)
    db.flush()
    audit(db, user, "followup.draft", "approval", approval.id)
    return {"approval_id": approval.id, "draft": text}


def _visit_out(v: SiteVisit) -> SiteVisitOut:
    return SiteVisitOut.model_validate(v).model_copy(update={"lead_name": v.lead.name or v.lead.phone, "property_title": v.property.title})


@router.get("/site-visits", response_model=list[SiteVisitOut])
def list_visits(db: Session = Depends(get_db), user=Depends(current_user)):
    q = db.query(SiteVisit).filter(SiteVisit.lead_id.in_(visible_leads(db.query(Lead.id), user)))
    return [_visit_out(v) for v in q.order_by(SiteVisit.scheduled_at)]


@router.post("/site-visits", response_model=SiteVisitOut, status_code=201)
def create_visit(body: SiteVisitIn, db: Session = Depends(get_db), user=Depends(current_user)):
    lead = get_lead(db, body.lead_id, user)
    prop = get_or_404(db, Property, body.property_id, "Property")
    if prop.availability != "available":
        raise HTTPException(409, f"Property is {prop.availability}")
    when = _aware(body.scheduled_at)
    if db.query(SiteVisit).filter_by(lead_id=lead.id, property_id=prop.id, scheduled_at=when).first():
        raise HTTPException(409, "This visit is already scheduled")
    provider, event_id, err = calendar.create_event(f"Site visit: {prop.title}", when,
                                                    f"Lead #{lead.id} {lead.name or ''} at {prop.location}. {body.notes or ''}")
    notes = "\n".join(x for x in [body.notes, err] if x) or None
    v = SiteVisit(lead_id=lead.id, property_id=prop.id, scheduled_at=when, calendar_provider=provider, calendar_event_id=event_id, notes=notes)
    db.add(v)
    db.flush()
    audit(db, user, "visit.create", "site_visit", v.id, calendar=provider)
    return _visit_out(v)


@router.patch("/site-visits/{vid}", response_model=SiteVisitOut)
def update_visit(vid: int, body: SiteVisitUpdate, db: Session = Depends(get_db), user=Depends(current_user)):
    v = get_or_404(db, SiteVisit, vid, "Site visit")
    get_lead(db, v.lead_id, user)
    v.status = body.status
    audit(db, user, "visit.update", "site_visit", v.id, status=body.status)
    return _visit_out(v)
