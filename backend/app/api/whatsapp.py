import json
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.database import SessionLocal, get_db
from app.core.logging import log
from app.core.security import current_user
from app.integrations import whatsapp
from app.models import ApprovalRequest, Conversation, Lead, Message, WebhookEvent
from app.schemas import ConversationOut, MessageOut, SendIn, SimulateIn
from app.services import pipeline
from app.services.common import audit, get_lead, visible_leads

router = APIRouter(prefix="/api/whatsapp", tags=["whatsapp"])
logger = logging.getLogger("propwise.whatsapp")
STATUS_RANK = {"accepted": 0, "sent": 1, "delivered": 2, "read": 3, "failed": 4}


@router.get("/webhook", response_class=PlainTextResponse)
def verify(mode: str = Query(alias="hub.mode"), token: str = Query(alias="hub.verify_token"),
           challenge: str = Query(alias="hub.challenge")):
    expected = get_settings().whatsapp_verify_token
    if mode == "subscribe" and expected and token == expected:
        return challenge
    raise HTTPException(403, "Webhook verification failed")


def _first_time(db: Session, key: str, kind: str) -> bool:
    """Inserts the dedupe key in a savepoint; False if Meta already delivered this event."""
    try:
        with db.begin_nested():
            db.add(WebhookEvent(dedupe_key=key, kind=kind))
        return True
    except IntegrityError:
        return False


def analyze_later(lead_id: int, text: str | None, msg_type: str, name: str | None) -> None:
    """Runs after Meta has its 200. The message is already saved, so a failure here loses no data: the broker sees it
    in Conversations and can use 'Draft a reply' on the lead."""
    db = SessionLocal()
    try:
        pipeline.analyze_inbound(db, db.get(Lead, lead_id), text, msg_type, name)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("inbound analysis failed", extra={"extra_fields": {"lead_id": lead_id}})
    finally:
        db.close()


@router.post("/webhook")
async def receive(request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    body = await request.body()
    if not whatsapp.verify_signature(body, request.headers.get("X-Hub-Signature-256")):
        raise HTTPException(401, "Invalid signature")
    try:
        payload = json.loads(body)
    except ValueError:
        raise HTTPException(400, "Body is not JSON")
    messages, statuses = whatsapp.parse_webhook(payload)
    processed = duplicates = 0
    for m in messages:
        if not _first_time(db, f"msg:{m.wa_message_id}", "message"):
            duplicates += 1
            continue
        lead = pipeline.store_inbound(db, m.phone, m.text, m.msg_type, m.name, m.wa_message_id)
        background.add_task(analyze_later, lead.id, m.text, m.msg_type, m.name)
        processed += 1
    for s in statuses:
        if not _first_time(db, f"status:{s.wa_message_id}:{s.status}", "status"):
            duplicates += 1
            continue
        msg = db.query(Message).filter_by(provider_message_id=s.wa_message_id).first()
        # statuses can arrive out of order: never move delivered back to sent
        if msg and STATUS_RANK.get(s.status, -1) > STATUS_RANK.get(msg.status, -1):
            msg.status, msg.error = s.status, s.error or msg.error
        processed += 1
    db.commit()  # the background analysis uses its own session and must see these rows
    log(logger, "webhook", processed=processed, duplicates=duplicates)
    return {"processed": processed, "duplicates": duplicates}  # always 200 so Meta stops retrying


@router.post("/simulate")
def simulate(body: SimulateIn, db: Session = Depends(get_db), user=Depends(current_user)):
    """Simulation mode: runs the same pipeline as a real inbound message. Nothing reaches WhatsApp."""
    result = pipeline.process_inbound(db, body.phone.lstrip("+"), body.text, "text", body.name, simulated=True)
    audit(db, user, "whatsapp.simulate_inbound", "lead", result["lead_id"])
    return result | {"simulated": True}


@router.get("/status")
def status(user=Depends(current_user)):
    s = get_settings()
    return {"mode": "live" if s.whatsapp_live else "simulation", "webhook_verify_token_set": bool(s.whatsapp_verify_token),
            "app_secret_set": bool(s.whatsapp_app_secret), "phone_number_id_set": bool(s.whatsapp_phone_number_id),
            "llm_provider": s.active_llm, "calendar": "google" if s.calendar_live else "local"}


@router.get("/conversations", response_model=list[ConversationOut])
def conversations(db: Session = Depends(get_db), user=Depends(current_user)):
    lead_ids = visible_leads(db.query(Lead.id), user)
    convs = db.query(Conversation).options(joinedload(Conversation.lead)).filter(Conversation.lead_id.in_(lead_ids)) \
        .order_by(Conversation.last_message_at.desc()).all()
    # one query for every conversation's latest message, instead of loading each full history
    newest = db.query(func.max(Message.id)).filter(Message.conversation_id.in_([c.id for c in convs])).group_by(Message.conversation_id)
    last = dict(db.query(Message.conversation_id, Message.body).filter(Message.id.in_(newest)).all())
    pending = dict(db.query(ApprovalRequest.lead_id, func.count()).filter_by(status="pending").group_by(ApprovalRequest.lead_id).all())
    return [ConversationOut(id=c.id, lead_id=c.lead_id, lead_name=c.lead.name, lead_phone=c.lead.phone,
                            lead_status=c.lead.status, last_message_at=c.last_message_at,
                            last_message=last.get(c.id), pending_approvals=pending.get(c.lead_id, 0)) for c in convs]


@router.get("/conversations/{lead_id}/messages", response_model=list[MessageOut])
def conversation_messages(lead_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    get_lead(db, lead_id, user)
    conv = db.query(Conversation).filter_by(lead_id=lead_id).first()
    return conv.messages if conv else []


@router.post("/send")
def send(body: SendIn, db: Session = Depends(get_db), user=Depends(current_user)):
    """Sends an approval that was already approved but failed to send (retry). New drafts go through /api/approvals."""
    approval = db.get(ApprovalRequest, body.approval_id)
    if not approval:
        raise HTTPException(404, "Approval not found")
    get_lead(db, approval.lead_id, user)
    if approval.status != "failed" or not pipeline.claim(db, approval.id, "failed"):
        raise HTTPException(409, f"Only failed sends can be retried here; this one is '{approval.status}'")
    msg = pipeline.send_approval(db, approval, approval.final_text or approval.draft)
    audit(db, user, "whatsapp.resend", "approval", approval.id, status=approval.status)
    return {"approval_id": approval.id, "status": approval.status, "message_id": getattr(msg, "id", None), "error": approval.error}
