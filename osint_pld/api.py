"""API REST para integração com a esteira de onboarding.

Rodar: uvicorn osint_pld.api:app --port 8080
POST /screen  {"doc": "...", "name": "...", "operator": "...", "legal_basis": "..."}
"""
from fastapi import FastAPI
from pydantic import BaseModel

from . import db as dbm
from .matching import screen as do_screen
from .normalize import doc_type
from .scoring import risk_score

app = FastAPI(title="osint-pld", version="0.1.0")
conn = dbm.connect("data/osint_pld.db")


class ScreenRequest(BaseModel):
    doc: str | None = None
    name: str | None = None
    operator: str = "api"
    legal_basis: str = "obrigacao_legal_circ_3978"
    fuzzy_threshold: float = 88.0


@app.post("/screen")
def screen(req: ScreenRequest):
    hits = do_screen(conn, doc=req.doc, name=req.name, fuzzy_threshold=req.fuzzy_threshold)
    result = risk_score(hits)
    result["doc_type"] = doc_type(req.doc) if req.doc else None
    result["hits"] = [h.to_dict() for h in hits]
    dbm.log_screening(conn, req.operator, req.doc, req.name, req.legal_basis, result["hits"])
    return result


@app.get("/health")
def health():
    total = conn.execute("SELECT COUNT(*) c FROM list_entries").fetchone()["c"]
    return {"status": "ok", "entries": total}
