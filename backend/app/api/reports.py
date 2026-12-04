"""Analytics (Reporting Assistant), audit log and onboarding config. Every figure is a query over stored rows."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import current_user, require_admin
from app.models import (Agency, AgentExecution, ApprovalRequest, AuditLog, FollowUp, Lead, Property, PropertyMatch,
                        SiteVisit)
from app.schemas import AgencyIn, AgencyOut
from app.services.common import audit

router = APIRouter(prefix="/api", tags=["reports"])


def overview_data(db: Session, include_demo: bool = True) -> dict:
    leads = db.query(Lead)
    props = db.query(Property)
    if not include_demo:
        leads, props = leads.filter(Lead.is_demo.is_(False)), props.filter(Property.is_demo.is_(False))
    lead_ids = leads.with_entities(Lead.id)
    by_status = dict(leads.with_entities(Lead.status, func.count()).group_by(Lead.status).all())
    total = sum(by_status.values())
    converted = by_status.get("converted", 0)

    since = datetime.now(timezone.utc) - timedelta(days=13)
    daily = {str(k): v for k, v in leads.filter(Lead.created_at >= since.replace(hour=0, minute=0, second=0))
                 .with_entities(func.date(Lead.created_at), func.count()).group_by(func.date(Lead.created_at)).all()}  # str(): sqlite gives text, postgres a date
    trend = [{"date": (since + timedelta(days=i)).date().isoformat(),
              "leads": daily.get((since + timedelta(days=i)).date().isoformat(), 0)} for i in range(14)]

    # time to first reply (lead created -> first approved send), from stored timestamps only
    pairs = leads.filter(Lead.first_response_at.isnot(None)).with_entities(Lead.created_at, Lead.first_response_at).all()
    mins = sorted((b - a).total_seconds() / 60 for a, b in pairs)
    fu = dict(db.query(FollowUp.status, func.count()).filter(FollowUp.lead_id.in_(lead_ids)).group_by(FollowUp.status).all())
    fu_done, fu_total = fu.get("done", 0), sum(v for k, v in fu.items() if k != "cancelled")
    appr = dict(db.query(ApprovalRequest.status, func.count()).filter(ApprovalRequest.lead_id.in_(lead_ids))
                .group_by(ApprovalRequest.status).all())
    decided = sum(v for k, v in appr.items() if k != "pending")
    approved = appr.get("sent", 0) + appr.get("simulated", 0) + appr.get("failed", 0)
    matched_props = db.query(func.count(func.distinct(PropertyMatch.property_id))).filter(PropertyMatch.lead_id.in_(lead_ids)).scalar()
    leads_with_match = db.query(func.count(func.distinct(PropertyMatch.lead_id))).filter(PropertyMatch.lead_id.in_(lead_ids)).scalar()
    avg_score = db.query(func.avg(PropertyMatch.score)).filter(PropertyMatch.lead_id.in_(lead_ids)).scalar()
    visits = dict(db.query(SiteVisit.status, func.count()).filter(SiteVisit.lead_id.in_(lead_ids)).group_by(SiteVisit.status).all())

    return {
        "includes_demo_data": include_demo,
        "demo_leads": db.query(func.count(Lead.id)).filter(Lead.is_demo.is_(True)).scalar(),
        "demo_properties": db.query(func.count(Property.id)).filter(Property.is_demo.is_(True)).scalar(),
        "total_leads": total,
        "new_leads": by_status.get("new", 0),
        "qualified_leads": by_status.get("qualified", 0),
        "high_intent_leads": by_status.get("high_intent", 0),
        "follow_up_leads": by_status.get("follow_up", 0),
        "not_suitable_leads": by_status.get("not_suitable", 0),
        "converted_leads": converted,
        "conversion_rate": round(converted / total * 100, 1) if total else None,
        "leads_by_status": by_status,
        "properties_listed": props.count(),
        "properties_available": props.filter(Property.availability == "available").count(),
        "properties_matched": matched_props,
        "leads_with_matches": leads_with_match,
        "avg_match_score": round(avg_score, 1) if avg_score is not None else None,
        "pending_follow_ups": fu.get("pending", 0),
        "follow_up_completion_rate": round(fu_done / fu_total * 100, 1) if fu_total else None,
        "site_visits_scheduled": visits.get("scheduled", 0),
        "site_visits_completed": visits.get("completed", 0),
        "pending_approvals": appr.get("pending", 0),
        "approval_rate": round(approved / decided * 100, 1) if decided else None,
        "median_minutes_to_first_reply": round(mins[len(mins) // 2], 1) if mins else None,
        "leads_trend": trend,
    }


@router.get("/analytics/overview")
def overview(include_demo: bool = True, db: Session = Depends(get_db), user=Depends(current_user)):
    data = overview_data(db, include_demo)
    recent = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(12).all()
    data["recent_activity"] = [{"action": a.action, "entity": a.entity, "entity_id": a.entity_id,
                                "actor": a.actor.name if a.actor else "system", "created_at": a.created_at} for a in recent]
    data["summary"] = summarize(data)
    return data


def summarize(d: dict) -> list[str]:
    """Reporting Assistant: plain sentences from the figures above. No figure is stated that is not in d."""
    out = []
    if d["total_leads"]:
        out.append(f"{d['total_leads']} leads in total; {d['high_intent_leads']} high intent and {d['qualified_leads']} qualified.")
    if d["pending_approvals"]:
        out.append(f"{d['pending_approvals']} drafted replies are waiting for approval.")
    if d["pending_follow_ups"]:
        out.append(f"{d['pending_follow_ups']} follow-ups are pending.")
    if d["median_minutes_to_first_reply"] is not None:
        out.append(f"Median time from first message to approved reply: {d['median_minutes_to_first_reply']} minutes.")
    if d["demo_leads"] and d["includes_demo_data"]:
        out.append(f"Figures include {d['demo_leads']} demo leads; switch demo data off to see only real business.")
    return out


@router.get("/analytics/agents")
def agent_stats(db: Session = Depends(get_db), user=Depends(current_user)):
    rows = db.query(AgentExecution.agent, AgentExecution.provider, AgentExecution.status, func.count(),
                    func.avg(AgentExecution.latency_ms), func.sum(AgentExecution.input_tokens), func.sum(AgentExecution.output_tokens)) \
        .group_by(AgentExecution.agent, AgentExecution.provider, AgentExecution.status).all()
    return [{"agent": a, "provider": p, "status": s, "runs": n, "avg_latency_ms": round(lat or 0, 1),
             "input_tokens": it, "output_tokens": ot} for a, p, s, n, lat, it, ot in rows]


@router.get("/audit-logs")
def audit_logs(entity: str | None = None, action: str | None = None, limit: int = Query(100, le=500),
               db: Session = Depends(get_db), admin=Depends(require_admin)):
    q = db.query(AuditLog)
    if entity:
        q = q.filter_by(entity=entity)
    if action:
        q = q.filter(AuditLog.action.like(f"{action}%"))
    return [{"id": a.id, "action": a.action, "entity": a.entity, "entity_id": a.entity_id, "detail": a.detail,
             "actor": a.actor.name if a.actor else "system", "created_at": a.created_at}
            for a in q.order_by(AuditLog.created_at.desc()).limit(limit)]


@router.get("/onboarding")
def onboarding(db: Session = Depends(get_db), user=Depends(current_user)):
    s = get_settings()
    a = db.query(Agency).first()
    real_props = db.query(Property).filter(Property.is_demo.is_(False)).count()
    from app.models import User
    return {
        "agency": AgencyOut.model_validate(a).model_dump() if a else None,
        "steps": [
            {"key": "account", "label": "Broker account", "done": True},
            {"key": "business", "label": "Business configuration", "done": bool(a)},
            {"key": "team", "label": "Add brokers", "done": db.query(User).count() > 1},
            {"key": "inventory", "label": "Import your properties", "done": real_props > 0, "detail": f"{real_props} real listings"},
            {"key": "whatsapp", "label": "Connect WhatsApp Cloud API", "done": s.whatsapp_live,
             "detail": "live" if s.whatsapp_live else "simulation mode: set WHATSAPP_* in .env"},
            {"key": "ai", "label": "AI provider", "done": s.active_llm != "rules",
             "detail": s.active_llm if s.active_llm != "rules" else "rules mode: set ANTHROPIC_API_KEY or GEMINI_API_KEY"},
            {"key": "calendar", "label": "Google Calendar (optional)", "done": s.calendar_live,
             "detail": "google" if s.calendar_live else "local calendar"},
        ],
    }


@router.put("/onboarding/agency", response_model=AgencyOut)
def save_agency(body: AgencyIn, db: Session = Depends(get_db), admin=Depends(require_admin)):
    a = db.query(Agency).first() or Agency(name=body.name)
    for k, v in body.model_dump().items():
        setattr(a, k, v)
    db.add(a)
    db.flush()
    audit(db, admin, "agency.update", "agency", a.id)
    return a
