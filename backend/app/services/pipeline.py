"""Lead-to-approval pipeline: extract -> merge -> qualify -> match -> draft -> approval request.

A plain function chain rather than LangGraph: the steps are linear, each is a pure agent call, and
the only pause (human approval) spans HTTP requests, so it is persisted as an ApprovalRequest row
instead of a checkpointed graph. Each step is traced as an AgentExecution under one trace_id.
"""

from datetime import datetime, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.agents import extraction, matching, qualification, response
from app.agents.llm import LLMUnavailable, call_json
from app.agents.trace import new_trace_id, run_agent
from app.integrations import whatsapp
from app.models import Agency, ApprovalRequest, Conversation, Lead, Message, Property, PropertyMatch
from app.schemas import LeadRequirements, MatchResult, Qualification

REQ_FIELDS = list(LeadRequirements.model_fields)
MATCH_KEEP = 20


def agency(db: Session) -> Agency | None:
    return db.query(Agency).first()


def known_locations(db: Session) -> dict[str, str]:
    return {loc: city for loc, city in db.query(Property.location, Property.city).distinct()}


def requirements_of(lead: Lead) -> LeadRequirements:
    return LeadRequirements.model_validate({f: getattr(lead, f, None) for f in REQ_FIELDS if getattr(lead, f, None) is not None})


def extract(db: Session, text: str, phone: str | None, lead_id=None, trace_id=None) -> LeadRequirements:
    def go():
        rules = extraction.extract_rules(text, phone, known_locations(db))
        try:
            res = call_json(extraction.LLM_SYSTEM, text, max_tokens=500)
        except LLMUnavailable:
            return rules, {"provider": "rules"}
        except Exception as exc:
            return rules, {"provider": "rules", "status": "fallback", "error": f"LLM failed: {exc}"}
        return extraction.merge_llm(res.data, rules, text), {"provider": res.provider, "input_tokens": res.input_tokens,
                                                             "output_tokens": res.output_tokens}
    return run_agent(db, "lead_intelligence", go, lead_id=lead_id, trace_id=trace_id, input={"chars": len(text)})


def merge_into_lead(lead: Lead, req: LeadRequirements) -> list[str]:
    """Newly stated values win (customers change their minds); unstated fields keep what we knew."""
    changed = []
    for f in REQ_FIELDS:
        new = getattr(req, f)
        if f == "phone" and lead.phone:
            continue
        if f == "amenities":
            merged = sorted(set(lead.amenities or []) | set(new))
            if merged != sorted(lead.amenities or []):
                lead.amenities, changed = merged, changed + [f]
        elif new not in (None, "") and getattr(lead, f) != new:
            setattr(lead, f, new)
            changed.append(f)
    return changed


def qualify_lead(db: Session, lead: Lead, message: str = "", trace_id=None) -> Qualification:
    req = requirements_of(lead)

    def go():
        cheapest = None
        if req.bedrooms or req.property_type:
            q = db.query(func.min(Property.price)).filter(Property.availability == "available")
            if req.intent:
                q = q.filter(Property.listing_type == ("rent" if req.intent == "rent" else "sale"))
            if req.bedrooms:
                q = q.filter(Property.bedrooms == req.bedrooms)
            if req.city:
                q = q.filter(Property.city == req.city)
            cheapest = q.scalar()
        a = agency(db)
        return qualification.qualify(req, message, (a.cities or None) if a else None, cheapest), {}

    q = run_agent(db, "lead_qualification", go, lead_id=lead.id, trace_id=trace_id, input=req.model_dump(exclude_none=True))
    if lead.status not in ("converted", "lost"):
        lead.status = q.status
    lead.qualification_reasons = q.reasons
    return q


def match_lead(db: Session, lead: Lead, limit: int = 5, trace_id=None) -> list[MatchResult]:
    req = requirements_of(lead)
    props = db.query(Property).filter(Property.availability == "available").all()
    # rank everything once (MATCH_KEEP is the most we store), persist that set, return the caller's top `limit`
    results = run_agent(db, "property_matching", lambda: (matching.match(req, props, MATCH_KEEP), {}),
                        lead_id=lead.id, trace_id=trace_id, input=req.model_dump(exclude_none=True))
    # drop matches that no longer fit (requirements changed, listing sold), so the lead page and analytics stay true
    db.query(PropertyMatch).filter(PropertyMatch.lead_id == lead.id,
                                   PropertyMatch.property_id.notin_([m.property_id for m in results])) \
        .delete(synchronize_session=False)
    for m in results:
        row = db.query(PropertyMatch).filter_by(lead_id=lead.id, property_id=m.property_id).first()
        if row:
            row.score, row.reasons = m.score, m.reasons
        else:
            db.add(PropertyMatch(lead_id=lead.id, property_id=m.property_id, score=m.score, reasons=m.reasons))
    return results[:limit]


def draft_for_lead(db: Session, lead: Lead, q: Qualification, matches: list[MatchResult], message: str, trace_id=None) -> ApprovalRequest:
    a = agency(db)
    req = requirements_of(lead)
    text = run_agent(db, "whatsapp_response",
                     lambda: response.draft_reply(req, q, matches, message, a.reply_signature if a else None),
                     lead_id=lead.id, trace_id=trace_id, input={"status": q.status, "matches": len(matches)})
    approval = ApprovalRequest(lead_id=lead.id, kind="reply", draft=text, status="pending",
                               context={"trace_id": trace_id, "qualification": q.model_dump(),
                                        "matches": [m.model_dump() for m in matches[:3]], "customer_message": message})
    db.add(approval)
    db.flush()
    return approval


def conversation_for(db: Session, lead: Lead) -> Conversation:
    conv = db.query(Conversation).filter_by(lead_id=lead.id).first()
    if not conv:
        conv = Conversation(lead_id=lead.id)
        db.add(conv)
        db.flush()
    return conv


def process_inbound(db: Session, phone: str, text: str | None, msg_type: str = "text", name: str | None = None,
                    provider_message_id: str | None = None, simulated: bool = False) -> dict:
    lead = store_inbound(db, phone, text, msg_type, name, provider_message_id, simulated)
    return analyze_inbound(db, lead, text, msg_type, name)


def store_inbound(db: Session, phone: str, text: str | None, msg_type: str = "text", name: str | None = None,
                  provider_message_id: str | None = None, simulated: bool = False) -> Lead:
    """The durable half: lead, conversation and message. Fast, no AI calls."""
    lead = db.query(Lead).filter_by(phone=phone).first()
    if not lead:
        lead = Lead(phone=phone, name=name, source="whatsapp", status="new")
        db.add(lead)
        db.flush()
    conv = conversation_for(db, lead)
    db.add(Message(conversation_id=conv.id, direction="in", msg_type=msg_type, simulated=simulated,
                   body=text if text is not None else f"[{msg_type} message: not supported yet]",
                   provider_message_id=provider_message_id, status="received"))
    conv.last_message_at = datetime.now(timezone.utc)
    return lead


def analyze_inbound(db: Session, lead: Lead, text: str | None, msg_type: str = "text", name: str | None = None) -> dict:
    """The AI half: extract, qualify, match, draft. Can be slow when an LLM provider is configured."""
    trace_id = new_trace_id()
    if text is None:
        # Unsupported type (image, voice, location...): store it, ask the broker to look, no AI draft.
        approval = ApprovalRequest(lead_id=lead.id, kind="reply", status="pending",
                                   draft="Thanks for your message. Could you type out what you are looking for (area, budget, bedrooms)? "
                                         "I can't open this attachment here.",
                                   context={"trace_id": trace_id, "unsupported_type": msg_type})
        db.add(approval)
        db.flush()
        return {"lead_id": lead.id, "approval_id": approval.id, "trace_id": trace_id, "unsupported": msg_type}

    req = extract(db, text, lead.phone, lead.id, trace_id)
    if name and not req.name:
        req.name = name  # WhatsApp profile name: given by the customer's own account
    changed = merge_into_lead(lead, req)
    q = qualify_lead(db, lead, text, trace_id)
    matches = match_lead(db, lead, 5, trace_id)
    approval = draft_for_lead(db, lead, q, matches, text, trace_id)
    return {"lead_id": lead.id, "approval_id": approval.id, "trace_id": trace_id, "changed_fields": changed,
            "status": q.status, "matches": len(matches)}


def claim(db: Session, approval_id: int, expected: str) -> bool:
    """Atomically moves an approval from `expected` to 'sending'. Only one caller can win, so two brokers
    approving the same draft at once cannot send it twice. Committed before the slow network send."""
    won = db.query(ApprovalRequest).filter_by(id=approval_id, status=expected) \
        .update({"status": "sending"}, synchronize_session=False) == 1
    db.commit()
    return won


def send_approval(db: Session, approval: ApprovalRequest, text: str) -> Message:
    """Sends (or simulates) an approved draft. Delivery is only ever set later by a status webhook."""
    lead = approval.lead
    conv = conversation_for(db, lead)
    if not lead.phone:
        approval.status, approval.error = "failed", "Lead has no phone number"
        return None
    result = whatsapp.send_text(lead.phone, text)
    msg = Message(conversation_id=conv.id, direction="out", body=text, simulated=result.simulated,
                  provider_message_id=result.provider_message_id,
                  status="simulated" if result.simulated else ("accepted" if result.ok else "failed"), error=result.error)
    db.add(msg)
    db.flush()
    approval.final_text, approval.message_id, approval.error = text, msg.id, result.error
    approval.status = "simulated" if result.simulated else ("sent" if result.ok else "failed")
    conv.last_message_at = datetime.now(timezone.utc)
    if result.ok and not lead.first_response_at:
        lead.first_response_at = datetime.now(timezone.utc)
    return msg
