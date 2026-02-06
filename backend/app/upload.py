from fastapi import APIRouter, UploadFile, Depends, HTTPException
from .deps import get_current_user
from sqlalchemy.orm import Session
from .database import SessionLocal
from . import models, rag_service
import os

router = APIRouter()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.post("/upload")
def upload(file: UploadFile, user=Depends(get_current_user), db: Session = Depends(get_db)):
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized")

    os.makedirs('assignment-upload', exist_ok=True)
    path = os.path.join('assignment-upload', file.filename)
    with open(path, 'wb') as f:
        f.write(file.file.read())
# https://ermin8n.app.n8n.cloud/webhook-test/assignment-upload
    assignment = models.create_assignment(db, user.get('user_id'), file.filename, path)

    job_id = rag_service.trigger_n8n_analysis(assignment.id, user, path)

    return {"job_id": job_id, "assignment_id": assignment.id}


