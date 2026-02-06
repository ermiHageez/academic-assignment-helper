import os
import re
import json
import re
import openai
from typing import List, Optional
from .database import SessionLocal
from . import models

N8N_WEBHOOK = os.getenv('N8N_WEBHOOK_URL')
OPENAI_KEY = os.getenv('OPENAI_API_KEY')
openai.api_key = OPENAI_KEY

# optional local embedding model
_local_embedder = None
try:
    from sentence_transformers import SentenceTransformer
    _local_embedder = SentenceTransformer('all-MiniLM-L6-v2')
except Exception:
    _local_embedder = None


def trigger_n8n_analysis(assignment_id: int, user: dict, file_path: str):
    payload = {
        'assignment_id': assignment_id,
        'student': {'id': user.get('user_id'), 'email': user.get('email')},
        'file_path': file_path
    }
    try:
        r = re.post(N8N_WEBHOOK, json=payload, timeout=10)
        r.raise_for_status()
        return r.json().get('job_id', f'job_{assignment_id}')
    except Exception:
        # graceful fallback: return a local job id
        return f'job_{assignment_id}'


def _embed_text(text: str):
    # Prefer local embedder when available (faster, offline)
    if _local_embedder is not None:
        emb = _local_embedder.encode([text])[0]
        return [float(x) for x in emb]

    if not OPENAI_KEY:
        return None
    try:
        res = openai.Embedding.create(input=text, model='text-embedding-3-small')
        return res['data'][0]['embedding']
    except Exception:
        return None


def seed_db_from_file(db, file_path: str = 'data/sample_academic_sources.json'):
    """Read sample JSON and ingest into academic_sources table with embeddings."""
    if not os.path.exists(file_path):
        return {"error": "file not found"}
    with open(file_path, 'r', encoding='utf-8') as f:
        items = json.load(f)
    inserted = []
    for item in items:
        text = item.get('full_text') or item.get('abstract') or item.get('title', '')
        emb = _embed_text(text) if text else None
        # store embedding as JSON string (pgvector may be available in DB separately)
        src = models.AcademicSource(
            title=item.get('title'),
            authors=item.get('authors'),
            publication_year=item.get('publication_year'),
            abstract=item.get('abstract'),
            full_text=item.get('full_text'),
            source_type=item.get('source_type'),
            embedding=json.dumps(emb) if emb is not None else None,
        )
        db.add(src)
        db.commit()
        db.refresh(src)
        inserted.append(src.id)
    return {"inserted": inserted}


def search_sources(db, q: str, k: int = 5):
    # try vector search if embeddings available; otherwise simple text lookup
    emb = _embed_text(q)
    if emb:
        # try pgvector vector similarity if available
        try:
            vec = '[' + ','.join(str(x) for x in emb) + ']'
            with SessionLocal() as s:
                conn = s.connection()
                sql = f"SELECT id, title, abstract FROM academic_sources ORDER BY embedding <-> '{vec}'::vector LIMIT {k};"
                rows = conn.execute(sql)
                return [dict(r) for r in rows]
        except Exception:
            # fall back to simple similarity using cosine over stored embeddings (if stored as JSON)
            pass

    sources = models.search_academic_sources_by_text(db, q, k)
    return [{"id": s.id, "title": s.title, "abstract": s.abstract} for s in sources]


def analyze_text(text: str, context: Optional[List[dict]] = None):
    """Perform an LLM analysis of the text with optional context and return structured JSON.
    Uses OpenAI if key present, otherwise returns a simple heuristic result."""
    if OPENAI_KEY:
        prompt = {
            "role": "system",
            "content": "You are an assistant that extracts assignment topic, key themes, research questions, academic level, and provides suggestions and citation recommendations in JSON."
        }
        user_msg = f"Analyze the following assignment text:\n\n{text}"
        if context:
            user_msg += "\n\nContext:\n" + json.dumps(context)
        try:
            resp = openai.ChatCompletion.create(
                model="gpt-4o-mini",
                messages=[prompt, {"role": "user", "content": user_msg}],
                max_tokens=800,
            )
            out = resp['choices'][0]['message']['content']
            # attempt to parse JSON from model
            m = re.search(r"\{[\s\S]*\}", out)
            if m:
                return json.loads(m.group(0))
            return {"raw": out}
        except Exception:
            return {"raw": "LLM request failed"}
    # fallback heuristic
    return {
        "topic": (text[:80] + "...") if text else None,
        "key_themes": [],
        "research_questions": [],
        "academic_level": "unknown",
        "suggestions": None,
    }
