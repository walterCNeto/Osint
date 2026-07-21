"""Lista consolidada de sanções do Conselho de Segurança da ONU (XML)."""
import xml.etree.ElementTree as ET

from ..normalize import normalize_name
from .base import get

UN_XML = "https://scsanctions.un.org/resources/xml/en/consolidated.xml"
SOURCE = "UN"


def _full_name(el) -> str:
    parts = [el.findtext(f"{tag}") or "" for tag in
             ("FIRST_NAME", "SECOND_NAME", "THIRD_NAME", "FOURTH_NAME")]
    return " ".join(p for p in parts if p).strip()


def fetch() -> list[dict]:
    root = ET.fromstring(get(UN_XML).content)
    rows = []
    for ind in root.iter("INDIVIDUAL"):
        name = _full_name(ind)
        if not name:
            continue
        rows.append({
            "source_ref": ind.findtext("DATAID"),
            "name": name,
            "name_norm": normalize_name(name),
            "entry_type": "PF",
            "program": ind.findtext("UN_LIST_TYPE"),
            "raw": {"listed_on": ind.findtext("LISTED_ON")},
        })
    for ent in root.iter("ENTITY"):
        name = ent.findtext("FIRST_NAME") or ""
        if not name:
            continue
        rows.append({
            "source_ref": ent.findtext("DATAID"),
            "name": name,
            "name_norm": normalize_name(name),
            "entry_type": "PJ",
            "program": ent.findtext("UN_LIST_TYPE"),
            "raw": {"listed_on": ent.findtext("LISTED_ON")},
        })
    return rows
