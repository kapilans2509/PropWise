from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models import AuditLog, Lead


def audit(db: Session, actor, action: str, entity: str, entity_id: int | None = None, **detail) -> None:
    db.add(AuditLog(actor_id=getattr(actor, "id", None), action=action, entity=entity, entity_id=entity_id, detail=detail))


def visible_leads(query, user):
    """Admins see every lead; brokers see leads assigned to them and the unassigned pool."""
    if user.role == "admin":
        return query
    return query.filter(or_(Lead.assigned_to_id == user.id, Lead.assigned_to_id.is_(None)))


def get_lead(db: Session, lead_id: int, user) -> Lead:
    lead = visible_leads(db.query(Lead), user).filter(Lead.id == lead_id).first()
    if not lead:
        raise HTTPException(404, "Lead not found")
    return lead


def get_or_404(db: Session, model, obj_id: int, label: str):
    obj = db.get(model, obj_id)
    if not obj:
        raise HTTPException(404, f"{label} not found")
    return obj
