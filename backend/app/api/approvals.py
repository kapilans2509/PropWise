from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import current_user
from app.models import ApprovalRequest, Lead
from app.schemas import ApprovalOut, ApproveIn, RejectIn
from app.services import pipeline
from app.services.common import audit, get_lead, visible_leads

router = APIRouter(prefix="/api/approvals", tags=["approvals"])


def _out(a: ApprovalRequest) -> ApprovalOut:
    return ApprovalOut.model_validate(a).model_copy(update={"lead_name": a.lead.name, "lead_phone": a.lead.phone})


def _pending(db: Session, approval_id: int, user) -> ApprovalRequest:
    a = db.get(ApprovalRequest, approval_id)
    if not a:
        raise HTTPException(404, "Approval not found")
    get_lead(db, a.lead_id, user)
    if a.status != "pending":
        raise HTTPException(409, f"Approval already {a.status}")
    return a


@router.get("", response_model=list[ApprovalOut])
def list_approvals(status: str | None = "pending", lead_id: int | None = None, db: Session = Depends(get_db), user=Depends(current_user)):
    q = db.query(ApprovalRequest).filter(ApprovalRequest.lead_id.in_(visible_leads(db.query(Lead.id), user)))
    if status and status != "all":
        q = q.filter(ApprovalRequest.status == status)
    if lead_id:
        q = q.filter(ApprovalRequest.lead_id == lead_id)
    return [_out(a) for a in q.order_by(ApprovalRequest.created_at.desc()).limit(200)]


@router.post("/{approval_id}/approve", response_model=ApprovalOut)
def approve(approval_id: int, body: ApproveIn | None = None, db: Session = Depends(get_db), user=Depends(current_user)):
    """Approve (optionally with edited text) and send through WhatsApp, or record a simulated send."""
    a = _pending(db, approval_id, user)
    text = (body.text if body and body.text else a.draft).strip()
    if not pipeline.claim(db, a.id, "pending"):
        raise HTTPException(409, "This draft was just approved or rejected by someone else")
    a.reviewer_id, a.decided_at = user.id, datetime.now(timezone.utc)
    pipeline.send_approval(db, a, text)
    audit(db, user, "approval.approve", "approval", a.id, edited=text != a.draft, result=a.status, error=a.error)
    return _out(a)


@router.post("/{approval_id}/reject", response_model=ApprovalOut)
def reject(approval_id: int, body: RejectIn | None = None, db: Session = Depends(get_db), user=Depends(current_user)):
    a = _pending(db, approval_id, user)
    if not pipeline.claim(db, a.id, "pending"):
        raise HTTPException(409, "This draft was just approved or rejected by someone else")
    a.status, a.reviewer_id, a.decided_at = "rejected", user.id, datetime.now(timezone.utc)
    a.error = body.reason if body else None
    audit(db, user, "approval.reject", "approval", a.id, reason=a.error)
    return _out(a)
