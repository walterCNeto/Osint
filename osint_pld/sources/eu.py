"""Lista consolidada de sanções financeiras da União Europeia (CSV).

Requer token gratuito do EU FSF (webgate) OU uso do espelho CSV publicado.
Deixe EU_CSV_URL apontando para o arquivo baixado localmente se preferir:
fetch(path='data/eu_fsf.csv').
"""
import csv
import io
from pathlib import Path

from ..normalize import normalize_name
from .base import get

EU_CSV_URL = ""  # preencher com a URL tokenizada do EU FSF (1.0/showBlob csv)
SOURCE = "EU"


def fetch(path: str | None = None) -> list[dict]:
    if path:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    elif EU_CSV_URL:
        text = get(EU_CSV_URL).text
    else:
        raise RuntimeError("Configure EU_CSV_URL ou passe path= para o CSV do EU FSF")
    rows = []
    reader = csv.DictReader(io.StringIO(text), delimiter=";")
    for rec in reader:
        name = rec.get("NameAlias_WholeName") or rec.get("Naal_wholename") or ""
        if not name:
            continue
        subject = (rec.get("Entity_SubjectType") or rec.get("Ent_subjecttype") or "").lower()
        rows.append({
            "source_ref": rec.get("Entity_LogicalId") or rec.get("Ent_id"),
            "name": name,
            "name_norm": normalize_name(name),
            "entry_type": "PF" if "person" in subject else ("PJ" if "enterprise" in subject else "UNKNOWN"),
            "program": rec.get("Entity_Regulation_Programme") or rec.get("Programme"),
            "raw": {},
        })
    return rows
