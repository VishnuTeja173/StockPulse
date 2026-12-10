"""Registration, login, profile and password change."""
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

import models
from app.core.security import create_access_token, get_current_user, get_password_hash, verify_password
from app.core.timeutil import to_iso_utc, utcnow
from app.db.session import get_db

router = APIRouter(prefix="/auth", tags=["auth"])


class UserCreate(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(default="", max_length=80)


class Token(BaseModel):
    access_token: str
    token_type: str


class ProfileUpdate(BaseModel):
    display_name: str = Field(default="", max_length=80)


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


def user_dict(user: models.User) -> dict:
    return {"id": user.id, "email": user.email, "role": user.role or "user",
            "display_name": user.display_name or "", "is_admin": user.is_admin,
            "created_at": to_iso_utc(user.created_at)}


def _normalise_email(email: str) -> str:
    email = email.strip().lower()
    if "@" not in email or email.startswith("@") or email.endswith("@"):
        raise HTTPException(status_code=400, detail="Enter a valid email address")
    return email


@router.post("/register", response_model=Token)
def register(body: UserCreate, db: Session = Depends(get_db)):
    email = _normalise_email(body.email)
    if db.query(models.User).filter(func.lower(models.User.email) == email).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    user = models.User(email=email, hashed_password=get_password_hash(body.password),
                       display_name=body.display_name.strip(), last_login_at=utcnow())
    db.add(user)
    db.commit()
    from app.domains.practice.service import account
    account(db, user)  # every new user starts with ₹1,00,000 of practice money
    return {"access_token": create_access_token({"sub": user.email}), "token_type": "bearer"}


@router.post("/login", response_model=Token)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    email = form_data.username.strip().lower()
    # Older accounts may have been stored with mixed-case emails.
    user = db.query(models.User).filter(func.lower(models.User.email) == email).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password",
                            headers={"WWW-Authenticate": "Bearer"})
    user.last_login_at = utcnow()
    db.commit()
    return {"access_token": create_access_token({"sub": user.email}), "token_type": "bearer"}


@router.get("/me")
def get_me(current_user: models.User = Depends(get_current_user)):
    return user_dict(current_user)


@router.patch("/me")
def update_me(body: ProfileUpdate, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    user.display_name = body.display_name.strip()
    db.commit()
    return user_dict(user)


@router.post("/change-password")
def change_password(body: PasswordChange, db: Session = Depends(get_db),
                    user: models.User = Depends(get_current_user)):
    if not verify_password(body.current_password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    user.hashed_password = get_password_hash(body.new_password)
    db.commit()
    return {"changed": True}
