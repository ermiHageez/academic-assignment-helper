from fastapi import FastAPI, Depends, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
import os

from backend import auth, models, rag_service
from app.database import SessionLocal, init_db

init_db()

app = FastAPI(title="Academic Assignment Helper")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@app.post('/auth/register')
def register(payload: auth.RegisterPayload, db: Session = Depends(get_db)):
    return auth.register(payload, db)


@app.post('/auth/login')
def login(payload: auth.LoginPayload, db: Session = Depends(get_db)):
    return auth.login(payload, db)


@app.post('/upload')
def upload_assignment(file: UploadFile = File(...), token_data: dict = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    os.makedirs('data/uploads', exist_ok=True)
    path = os.path.join('data', 'uploads', file.filename)
    with open(path, 'wb') as f:
        f.write(file.file.read())

    assignment = models.create_assignment(db, token_data['user_id'], file.filename, path)

    job_id = rag_service.trigger_n8n_analysis(assignment.id, token_data, path)

    return {"job_id": job_id, "assignment_id": assignment.id}


@app.get('/analysis/{assignment_id}')
def get_analysis(assignment_id: int, token_data: dict = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    result = models.get_analysis_by_assignment(db, assignment_id)
    if not result:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return result


@app.get('/sources')
def search_sources(q: str, k: int = 5, token_data: dict = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    return rag_service.search_sources(db, q, k)
