from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import create_token, current_user, hash_password, require_admin, verify_password
from app.models import User
from app.schemas import LoginIn, RegisterIn, TokenOut, UserOut
from app.services.common import audit

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    """The first account becomes the agency admin (onboarding). After that, only admins add brokers via /api/users."""
    if db.query(User).count() > 0:
        raise HTTPException(403, "Registration is closed; ask your agency admin to add you")
    user = User(name=body.name, email=body.email.lower(), password_hash=hash_password(body.password), role="admin", phone=body.phone)
    db.add(user)
    db.flush()
    audit(db, user, "user.register", "user", user.id, role="admin")
    return TokenOut(access_token=create_token(user.id, user.role), user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter_by(email=body.email.lower()).first()
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    audit(db, user, "user.login", "user", user.id)
    return TokenOut(access_token=create_token(user.id, user.role), user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(user=Depends(current_user)):
    return user


users = APIRouter(prefix="/api/users", tags=["users"])


@users.get("", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), user=Depends(current_user)):
    return db.query(User).order_by(User.name).all()


@users.post("", response_model=UserOut, status_code=201)
def add_broker(body: RegisterIn, db: Session = Depends(get_db), admin=Depends(require_admin)):
    if db.query(User).filter_by(email=body.email.lower()).first():
        raise HTTPException(409, "A user with this email already exists")
    u = User(name=body.name, email=body.email.lower(), password_hash=hash_password(body.password), role="broker", phone=body.phone)
    db.add(u)
    db.flush()
    audit(db, admin, "user.create", "user", u.id, role="broker")
    return u
