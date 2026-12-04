import csv
import io

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from pydantic import ValidationError
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import current_user
from app.models import Property
from app.schemas import PropertyCreate, PropertyOut, PropertyUpdate
from app.services.common import audit, get_or_404

router = APIRouter(prefix="/api/properties", tags=["properties"])
CITY_CODES = {"Bengaluru": "BLR", "Chennai": "MAA", "Hyderabad": "HYD", "Pune": "PNQ", "Mumbai": "BOM"}


def next_code(db: Session, city: str) -> str:
    prefix = f"PW-{CITY_CODES.get(city, city[:3].upper())}-"
    n = db.query(func.count(Property.id)).filter(Property.code.like(f"{prefix}%")).scalar() + 1
    while db.query(Property).filter_by(code=f"{prefix}{n:03d}").first():
        n += 1
    return f"{prefix}{n:03d}"


@router.get("", response_model=list[PropertyOut])
def list_properties(q: str | None = None, city: str | None = None, location: str | None = None,
                    min_price: int | None = Query(None, ge=0), max_price: int | None = Query(None, ge=0),
                    bedrooms: int | None = None, listing_type: str | None = None, availability: str | None = None,
                    property_type: str | None = None, limit: int = Query(200, le=500), offset: int = 0,
                    db: Session = Depends(get_db), user=Depends(current_user)):
    query = db.query(Property)
    if q:
        like = f"%{q}%"
        query = query.filter(or_(Property.title.ilike(like), Property.code.ilike(like), Property.location.ilike(like),
                                 Property.description.ilike(like)))
    for col, val in ((Property.city, city), (Property.bedrooms, bedrooms), (Property.listing_type, listing_type),
                     (Property.availability, availability), (Property.property_type, property_type)):
        if val is not None:
            query = query.filter(col == val)
    if location:
        query = query.filter(Property.location.ilike(f"%{location}%"))
    if min_price is not None:
        query = query.filter(Property.price >= min_price)
    if max_price is not None:
        query = query.filter(Property.price <= max_price)
    return query.order_by(Property.created_at.desc()).offset(offset).limit(limit).all()


@router.post("", response_model=PropertyOut, status_code=201)
def create_property(body: PropertyCreate, db: Session = Depends(get_db), user=Depends(current_user)):
    data = body.model_dump()
    data["code"] = data["code"] or next_code(db, body.city)
    if db.query(Property).filter_by(code=data["code"]).first():
        raise HTTPException(409, f"Property ID {data['code']} already exists")
    p = Property(**data)
    db.add(p)
    db.flush()
    audit(db, user, "property.create", "property", p.id, code=p.code)
    return p


@router.post("/import")
def import_csv(file: UploadFile = File(...), db: Session = Depends(get_db), user=Depends(current_user)):
    """Onboarding import. Columns match property fields; amenities/images separated by '|'. Bad rows are reported, not fatal."""
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(415, "Upload a .csv file")
    raw = file.file.read(5 * 1024 * 1024 + 1)
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(413, "CSV larger than 5 MB")
    created, errors = [], []
    for i, row in enumerate(csv.DictReader(io.StringIO(raw.decode("utf-8-sig", errors="replace"))), start=2):
        row = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
        for k in ("amenities", "images"):
            row[k] = [x.strip() for x in row.get(k, "").split("|") if x.strip()]
        row = {k: v for k, v in row.items() if v not in ("", None)}
        try:
            body = PropertyCreate.model_validate(row)
        except ValidationError as exc:
            errors.append({"row": i, "error": "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())})
            continue
        data = body.model_dump()
        data["code"] = data["code"] or next_code(db, body.city)
        if db.query(Property).filter_by(code=data["code"]).first():
            errors.append({"row": i, "error": f"duplicate property ID {data['code']}"})
            continue
        db.add(Property(**data))
        db.flush()
        created.append(data["code"])
    audit(db, user, "property.import", "property", None, created=len(created), errors=len(errors))
    return {"created": len(created), "codes": created, "errors": errors}


@router.get("/{prop_id}", response_model=PropertyOut)
def read_property(prop_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    return get_or_404(db, Property, prop_id, "Property")


@router.patch("/{prop_id}", response_model=PropertyOut)
def update_property(prop_id: int, body: PropertyUpdate, db: Session = Depends(get_db), user=Depends(current_user)):
    p = get_or_404(db, Property, prop_id, "Property")
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(p, k, v)
    audit(db, user, "property.update", "property", p.id, fields=sorted(data))
    return p


@router.delete("/{prop_id}", status_code=204)
def delete_property(prop_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    p = get_or_404(db, Property, prop_id, "Property")
    db.delete(p)
    audit(db, user, "property.delete", "property", prop_id, code=p.code)
    return Response(status_code=204)
