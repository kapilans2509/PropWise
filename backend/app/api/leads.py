from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import current_user
from app.models import Conversation, Lead, LeadNote, PropertyMatch, User
from app.schemas import LeadCreate, LeadDetail, LeadOut, LeadUpdate, MessageOut, NoteIn, NoteOut
from app.services.common import audit, get_lead, visible_leads

router = APIRouter(prefix="/api/leads", tags=["leads"])


@router.get("", response_model=list[LeadOut])
def list_leads(q: str | None = None, status: str | None = None, location: str | None = None,
               budget_min: int | None = Query(None, ge=0), budget_max: int | None = Query(None, ge=0),
               assigned_to_id: int | None = None, limit: int = Query(200, le=500), offset: int = 0,
               db: Session = Depends(get_db), user=Depends(current_user)):
    query = visible_leads(db.query(Lead), user)
    if q:
        like = f"%{q}%"
        query = query.filter(or_(Lead.name.ilike(like), Lead.phone.ilike(like), Lead.location.ilike(like), Lead.city.ilike(like)))
    if status:
        query = query.filter(Lead.status == status)
    if location:
        query = query.filter(or_(Lead.location.ilike(f"%{location}%"), Lead.city.ilike(f"%{location}%")))
    # budget filters apply to the lead's stated ceiling
    if budget_min is not None:
        query = query.filter(Lead.budget_max >= budget_min)
    if budget_max is not None:
        query = query.filter(Lead.budget_max <= budget_max)
    if assigned_to_id:
        query = query.filter(Lead.assigned_to_id == assigned_to_id)
    return query.order_by(Lead.updated_at.desc()).offset(offset).limit(limit).all()


def _check_assignee(db: Session, assignee_id: int | None):
    if assignee_id and not db.get(User, assignee_id):
        raise HTTPException(422, "Assigned broker does not exist")


@router.post("", response_model=LeadOut, status_code=201)
def create_lead(body: LeadCreate, db: Session = Depends(get_db), user=Depends(current_user)):
    _check_assignee(db, body.assigned_to_id)
    if body.phone and db.query(Lead).filter_by(phone=body.phone).first():
        raise HTTPException(409, "A lead with this phone number already exists")
    lead = Lead(**body.model_dump())
    db.add(lead)
    db.flush()
    audit(db, user, "lead.create", "lead", lead.id)
    return lead


@router.get("/{lead_id}", response_model=LeadDetail)
def read_lead(lead_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    return get_lead(db, lead_id, user)


@router.patch("/{lead_id}", response_model=LeadOut)
def update_lead(lead_id: int, body: LeadUpdate, db: Session = Depends(get_db), user=Depends(current_user)):
    lead = get_lead(db, lead_id, user)
    data = body.model_dump(exclude_unset=True)
    _check_assignee(db, data.get("assigned_to_id"))
    for k, v in data.items():
        setattr(lead, k, v)
    if data.get("status") == "converted" and not lead.converted_at:
        from app.models import now
        lead.converted_at = now()
    try:
        db.flush()
    except IntegrityError:
        raise HTTPException(409, "Another lead already has this phone number")
    audit(db, user, "lead.update", "lead", lead.id, fields=sorted(data))
    return lead


@router.delete("/{lead_id}", status_code=204)
def delete_lead(lead_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    lead = get_lead(db, lead_id, user)
    db.delete(lead)
    audit(db, user, "lead.delete", "lead", lead_id)
    return Response(status_code=204)


@router.post("/{lead_id}/notes", response_model=NoteOut, status_code=201)
def add_note(lead_id: int, body: NoteIn, db: Session = Depends(get_db), user=Depends(current_user)):
    get_lead(db, lead_id, user)
    note = LeadNote(lead_id=lead_id, author_id=user.id, body=body.body)
    db.add(note)
    db.flush()
    audit(db, user, "lead.note", "lead", lead_id)
    return note


@router.get("/{lead_id}/messages", response_model=list[MessageOut])
def lead_messages(lead_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    get_lead(db, lead_id, user)
    conv = db.query(Conversation).filter_by(lead_id=lead_id).first()
    return conv.messages if conv else []


@router.get("/{lead_id}/matches")
def lead_matches(lead_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    get_lead(db, lead_id, user)
    rows = db.query(PropertyMatch).filter_by(lead_id=lead_id).order_by(PropertyMatch.score.desc()).all()
    return [{"property_id": r.property_id, "code": r.property.code, "title": r.property.title, "location": r.property.location,
             "price": r.property.price, "listing_type": r.property.listing_type, "availability": r.property.availability,
             "score": r.score, "reasons": r.reasons} for r in rows]
