"""Portal da Transparência (CGU) — CEIS, CNEP, CEPIM, Acordos de Leniência e PEP.

API oficial: https://api.portaldatransparencia.gov.br
Requer chave gratuita (cadastro por e-mail gov.br) enviada no header
'chave-api-dados'. Exporte PORTAL_TRANSPARENCIA_KEY no ambiente.

Alternativa sem API: baixar os CSVs de dados abertos do Portal
(https://portaldatransparencia.gov.br/download-de-dados) e carregar com
load_csv(source, path).
"""
import csv
import io
import os
from pathlib import Path

import httpx

from ..normalize import normalize_name, only_digits

BASE = "https://api.portaldatransparencia.gov.br/api-de-dados"
ENDPOINTS = {
    "CEIS": "/ceis",
    "CNEP": "/cnep",
    "CEPIM": "/cepim",
    "LENIENCIA": "/acordos-leniencia",
    "PEP": "/peps",
}


def _key() -> str:
    k = os.environ.get("PORTAL_TRANSPARENCIA_KEY", "")
    if not k:
        raise RuntimeError("Defina PORTAL_TRANSPARENCIA_KEY (chave da API do Portal da Transparência)")
    return k


def fetch(source: str, max_pages: int = 10_000) -> list[dict]:
    """Pagina o endpoint inteiro. Atenção: PEP é grande; rode fora de horário de pico."""
    url = BASE + ENDPOINTS[source]
    headers = {"chave-api-dados": _key()}
    rows, page = [], 1
    with httpx.Client(timeout=60, headers=headers) as client:
        while page <= max_pages:
            r = client.get(url, params={"pagina": page})
            r.raise_for_status()
            batch = r.json()
            if not batch:
                break
            for rec in batch:
                rows.extend(_normalize_record(source, rec))
            page += 1
    return rows


def _normalize_record(source: str, rec: dict) -> list[dict]:
    out = []
    if source == "PEP":
        name = rec.get("nome") or ""
        doc = only_digits(rec.get("cpf") or "")
        if name:
            out.append({
                "source_ref": str(rec.get("id", "")),
                "name": name,
                "name_norm": normalize_name(name),
                "doc": doc or None,   # CPF vem mascarado na API -> None se incompleto
                "entry_type": "PF",
                "program": (rec.get("funcao") or {}).get("descricaoFuncao") if isinstance(rec.get("funcao"), dict) else rec.get("descricaoFuncao"),
                "raw": rec,
            })
    else:  # CEIS / CNEP / CEPIM / LENIENCIA
        pessoa = rec.get("pessoa") or rec.get("sancionado") or {}
        name = pessoa.get("nome") or rec.get("nomeSancionado") or rec.get("razaoSocial") or ""
        doc = only_digits(
            pessoa.get("codigoFormatado")
            or rec.get("cnpjFormatado")
            or rec.get("cpfFormatado")
            or ""
        )
        if name:
            out.append({
                "source_ref": str(rec.get("id", "")),
                "name": name,
                "name_norm": normalize_name(name),
                "doc": doc if len(doc) in (11, 14) else None,
                "entry_type": "PJ" if len(doc) == 14 else ("PF" if len(doc) == 11 else "UNKNOWN"),
                "program": (rec.get("tipoSancao") or {}).get("descricaoResumida") if isinstance(rec.get("tipoSancao"), dict) else rec.get("tipoSancao"),
                "raw": rec,
            })
    return out


def load_csv(source: str, path: str, name_col: str, doc_col: str | None = None,
             program_col: str | None = None, delimiter: str = ";",
             encoding: str = "latin-1") -> list[dict]:
    """Carrega dump CSV de dados abertos do Portal (alternativa à API)."""
    text = Path(path).read_text(encoding=encoding, errors="replace")
    rows = []
    for i, rec in enumerate(csv.DictReader(io.StringIO(text), delimiter=delimiter)):
        name = (rec.get(name_col) or "").strip()
        if not name:
            continue
        doc = only_digits(rec.get(doc_col, "")) if doc_col else ""
        rows.append({
            "source_ref": str(i),
            "name": name,
            "name_norm": normalize_name(name),
            "doc": doc if len(doc) in (11, 14) else None,
            "entry_type": "PJ" if len(doc) == 14 else ("PF" if len(doc) == 11 else "UNKNOWN"),
            "program": (rec.get(program_col) or "").strip() if program_col else None,
            "raw": rec,
        })
    return rows
