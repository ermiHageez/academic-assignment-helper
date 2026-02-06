from fastapi import APIRouter, HTTPException, Depends
from passlib.context import CryptContext
from jose import jwt
from datetime import datetime, timedelta
from pydantic import BaseModel
from sqlalchemy.orm import Session
import os

from . import models
from .database import SessionLocal

SECRET = os.getenv("JWT_SECRET_KEY", "change_me")
ALGORITHM = "HS256"

router = APIRouter()
pwd = CryptContext(schemes=["bcrypt"])


class LoginPayload(BaseModel):
    email: str
    password: str


class RegisterPayload(BaseModel):
    email: str
    password: str
    full_name: str = ""
    student_id: str = ""


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("/auth/health")
def health():
    return {"message": "Auth service is healthy"}


def verify_password(plain_password, hashed_password):
    return pwd.verify(plain_password, hashed_password)


def get_password_hash(password):
    return pwd.hash(password)


def create_access_token(data: dict, expires_minutes: int = 60):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=expires_minutes)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET, algorithm=ALGORITHM)


@router.post("/auth/register")
def register(payload: RegisterPayload, db: Session = Depends(get_db)):
    existing = models.get_student_by_email(db, payload.email)
    if existing:
        raise HTTPException(status_code=400, detail="User exists")
    user = models.create_student(db, payload.email, get_password_hash(payload.password), payload.full_name, payload.student_id)
    return {"id": user.id, "email": user.email}


@router.post("/auth/login")
def login(payload: LoginPayload, db: Session = Depends(get_db)):
    user = models.get_student_by_email(db, payload.email)
    if not user or not pwd.verify(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_access_token({"user_id": user.id, "email": user.email, "role": "student"})
    return {"access_token": token, "token_type": "bearer"}