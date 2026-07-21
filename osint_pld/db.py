"""Camada de persistência (SQLite). Uma linha por entrada de lista restritiva."""
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS list_entries (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,            -- OFAC_SDN, UN, EU, CEIS, CNEP, CEPIM, PEP, ...
    source_ref TEXT,                 -- id na fonte original
    entry_type TEXT,                 -- PF | PJ | UNKNOWN
    name TEXT NOT NULL,
    name_norm TEXT NOT NULL,
    doc TEXT,                        -- CPF/CNPJ (apenas dígitos), quando a fonte traz
    country TEXT,
    program TEXT,                    -- programa de sanção / órgão sancionador
    raw JSON,                        -- registro original completo
    loaded_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_entries_doc ON list_entries(doc);
CREATE INDEX IF NOT EXISTS idx_entries_name_norm ON list_entries(name_norm);
CREATE INDEX IF NOT EXISTS idx_entries_source ON list_entries(source);

CREATE TABLE IF NOT EXISTS source_runs (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    rows_loaded INTEGER,
    status TEXT,
    detail TEXT
);

-- Trilha de auditoria LGPD/PLD: toda consulta fica registrada
CREATE TABLE IF NOT EXISTS screening_log (
    id INTEGER PRIMARY KEY,
    ts TEXT NOT NULL,
    operator TEXT,                   -- quem consultou
    query_doc TEXT,                  -- hash ou doc, conforme política de retenção
    query_name TEXT,
    legal_basis TEXT,                -- ex.: 'obrigacao_legal_circ_3978', 'consentimento'
    n_hits INTEGER,
    result JSON
);
"""


def connect(db_path: str | Path = "data/osint_pld.db") -> sqlite3.Connection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def replace_source(conn: sqlite3.Connection, source: str, rows: list[dict]) -> int:
    """Recarga full da fonte (idempotente)."""
    started = utcnow()
    conn.execute("DELETE FROM list_entries WHERE source = ?", (source,))
    conn.executemany(
        """INSERT INTO list_entries
           (source, source_ref, entry_type, name, name_norm, doc, country, program, raw, loaded_at)
           VALUES (:source, :source_ref, :entry_type, :name, :name_norm, :doc, :country, :program, :raw, :loaded_at)""",
        [
            {
                "source": source,
                "source_ref": r.get("source_ref"),
                "entry_type": r.get("entry_type", "UNKNOWN"),
                "name": r["name"],
                "name_norm": r["name_norm"],
                "doc": r.get("doc"),
                "country": r.get("country"),
                "program": r.get("program"),
                "raw": json.dumps(r.get("raw", {}), ensure_ascii=False),
                "loaded_at": started,
            }
            for r in rows
        ],
    )
    conn.execute(
        "INSERT INTO source_runs (source, started_at, finished_at, rows_loaded, status) VALUES (?,?,?,?,?)",
        (source, started, utcnow(), len(rows), "ok"),
    )
    conn.commit()
    return len(rows)


def log_screening(conn, operator, query_doc, query_name, legal_basis, hits) -> None:
    conn.execute(
        "INSERT INTO screening_log (ts, operator, query_doc, query_name, legal_basis, n_hits, result) VALUES (?,?,?,?,?,?,?)",
        (utcnow(), operator, query_doc, query_name, legal_basis, len(hits),
         json.dumps(hits, ensure_ascii=False, default=str)),
    )
    conn.commit()
