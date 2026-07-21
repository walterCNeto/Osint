"""OFAC SDN (Specially Designated Nationals) — CSV público do Tesouro dos EUA."""
import csv
import io

from ..normalize import normalize_name
from .base import get

SDN_CSV = "https://www.treasury.gov/ofac/downloads/sdn.csv"
SOURCE = "OFAC_SDN"


def fetch() -> list[dict]:
    text = get(SDN_CSV).text
    rows = []
    reader = csv.reader(io.StringIO(text))
    for rec in reader:
        if len(rec) < 3 or rec[0] == "-0-":
            continue
        ent_num, name, sdn_type = rec[0], rec[1], rec[2]
        program = rec[3] if len(rec) > 3 else None
        rows.append({
            "source_ref": ent_num,
            "name": name,
            "name_norm": normalize_name(name),
            "entry_type": "PJ" if sdn_type == "-0-" else ("PF" if sdn_type.lower() == "individual" else "UNKNOWN"),
            "program": program,
            "raw": {"sdn_type": sdn_type, "program": program},
        })
    return rows
