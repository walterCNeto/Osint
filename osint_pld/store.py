"""Armazenamento SQLite da watchlist e trilha de auditoria.

LGPD: o log de screening guarda apenas SHA-256 do documento consultado,
nunca o CPF/CNPJ em claro. Retenção configurável (purge_audit).
"""
import hashlib
import json
import sqlite3
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS watchlist (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,          -- OFAC, ONU, CEIS, CNEP, PEP, MEDIA
    category TEXT NOT NULL,        -- SANCTION, PEP, DEBARMENT, ADVERSE_MEDIA
    name TEXT NOT NULL,
    name_norm TEXT NOT NULL,
    doc TEXT,                      -- CPF/CNPJ quando a fonte publica (só dígitos)
    entity_type TEXT,              -- PF ou PJ
    extra TEXT,                    -- JSON com metadados da fonte
    loaded_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_watchlist_doc ON watchlist(doc);
CREATE INDEX IF NOT EXISTS ix_watchlist_norm ON watchlist(name_norm);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY,
    ts REAL NOT NULL,
    doc_hash TEXT,                 -- SHA-256 do documento, nunca em claro
    name_queried TEXT,
    n_hits INTEGER,
    max_score REAL,
    decision TEXT,
    detail TEXT                    -- JSON dos hits (ids da watchlist + scores)
);
"""


def doc_hash(doc: str) -> str:
    return hashlib.sha256(doc.encode()).hexdigest()


class Store:
    def __init__(self, path: str | Path = "osint_pld.db"):
        # check_same_thread=False: o FastAPI roda endpoints em threadpool;
        # para leitura + escritas curtas de log isso é seguro no SQLite.
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def clear_source(self, source: str):
        self.conn.execute("DELETE FROM watchlist WHERE source = ?", (source,))
        self.conn.commit()

    def add_entries(self, rows: list[dict]):
        now = time.time()
        self.conn.executemany(
            "INSERT INTO watchlist (source, category, name, name_norm, doc, "
            "entity_type, extra, loaded_at) VALUES (?,?,?,?,?,?,?,?)",
            [
                (
                    r["source"], r["category"], r["name"], r["name_norm"],
                    r.get("doc"), r.get("entity_type"),
                    json.dumps(r.get("extra", {}), ensure_ascii=False), now,
                )
                for r in rows
            ],
        )
        self.conn.commit()

    def by_doc(self, doc: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM watchlist WHERE doc = ?", (doc,)
        ).fetchall()

    def all_names(self, entity_type: str | None = None) -> list[sqlite3.Row]:
        q = "SELECT id, source, category, name, name_norm, entity_type FROM watchlist"
        if entity_type:
            return self.conn.execute(
                q + " WHERE entity_type = ? OR entity_type IS NULL", (entity_type,)
            ).fetchall()
        return self.conn.execute(q).fetchall()

    def get(self, wid: int) -> sqlite3.Row:
        return self.conn.execute(
            "SELECT * FROM watchlist WHERE id = ?", (wid,)
        ).fetchone()

    def log_screening(self, doc: str | None, name: str, hits: list[dict],
                      decision: str):
        self.conn.execute(
            "INSERT INTO audit_log (ts, doc_hash, name_queried, n_hits, "
            "max_score, decision, detail) VALUES (?,?,?,?,?,?,?)",
            (
                time.time(),
                doc_hash(doc) if doc else None,
                name,
                len(hits),
                max((h["score"] for h in hits), default=0.0),
                decision,
                json.dumps(hits, ensure_ascii=False),
            ),
        )
        self.conn.commit()

    def purge_audit(self, older_than_days: int):
        """Retenção LGPD: expurga logs além do prazo definido na política."""
        cutoff = time.time() - older_than_days * 86400
        self.conn.execute("DELETE FROM audit_log WHERE ts < ?", (cutoff,))
        self.conn.commit()

    def stats(self) -> dict:
        rows = self.conn.execute(
            "SELECT source, category, COUNT(*) n FROM watchlist "
            "GROUP BY source, category"
        ).fetchall()
        return {f"{r['source']}/{r['category']}": r["n"] for r in rows}
