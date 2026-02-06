from fastapi import FastAPI, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from .auth import router as auth_router
from .upload import router as upload_router
from .database import SessionLocal
from . import rag_service, models
import os

app = FastAPI()
app.include_router(auth_router)
app.include_router(upload_router)


def get_db():
	db = SessionLocal()
	try:
		yield db
	finally:
		db.close()


class SeedRequest(BaseModel):
	file_path: str = 'data/sample_academic_sources.json'


@app.post('/seed-db')
def seed_db(req: SeedRequest, db: Session = Depends(get_db)):
	res = rag_service.seed_db_from_file(db, req.file_path)
	return res


class RagQuery(BaseModel):
	q: str
	k: int = 5


@app.post('/internal/rag-search')
def internal_rag_search(req: RagQuery, db: Session = Depends(get_db)):
	return rag_service.search_sources(db, req.q, req.k)


class AnalyzeRequest(BaseModel):
	text: str
	context: list = None
	assignment_id: int = None


@app.post('/internal/analyze')
def internal_analyze(req: AnalyzeRequest, db: Session = Depends(get_db)):
	result = rag_service.analyze_text(req.text, req.context)
	if req.assignment_id:
		models.insert_analysis(db, req.assignment_id, result if isinstance(result, dict) else {"raw": result})
	return result