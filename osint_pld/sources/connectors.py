"""Conectores das fontes públicas.

Cada conector baixa/parseia a fonte e devolve linhas prontas para o Store.
URLs oficiais (rode a partir da sua rede; algumas exigem chave de API):

- OFAC SDN (CSV):  https://www.treasury.gov/ofac/downloads/sdn.csv
- ONU Consolidada (XML): https://scsanctions.un.org/resources/xml/en/consolidated.xml
- CEIS / CNEP / PEP: API do Portal da Transparência
  https://api.portaldatransparencia.gov.br/api-de-dados/{ceis|cnep|peps}
  Header obrigatório: chave-api-dados (cadastro gratuito no portal)
- União Europeia (XML): https://webgate.ec.europa.eu/fsd/fsf (exige registro)
"""
import csv
import io
import xml.etree.ElementTree as ET

import requests

from ..normalize import normalize_name
from ..validators import only_digits

PORTAL_BASE = "https://api.portaldatransparencia.gov.br/api-de-dados"


def _row(source, category, name, doc=None, entity_type=None, extra=None):
    return {
        "source": source,
        "category": category,
        "name": name,
        "name_norm": normalize_name(name, is_company=(entity_type == "PJ")),
        "doc": only_digits(doc) if doc else None,
        "entity_type": entity_type,
        "extra": extra or {},
    }


def load_ofac_sdn(csv_text: str) -> list[dict]:
    """Parseia o sdn.csv da OFAC (sem header; col 1=nome, col 2=tipo)."""
    rows = []
    for rec in csv.reader(io.StringIO(csv_text)):
        if len(rec) < 3 or rec[0] == "":
            continue
        name = rec[1].strip()
        sdn_type = (rec[2] or "").strip().lower()
        etype = "PF" if sdn_type == "individual" else ("PJ" if sdn_type else None)
        if name and name != "-0-":
            rows.append(_row("OFAC", "SANCTION", name, entity_type=etype,
                             extra={"sdn_uid": rec[0], "program": rec[3] if len(rec) > 3 else None}))
    return rows


def load_un_consolidated(xml_text: str) -> list[dict]:
    """Parseia a lista consolidada do CSNU (INDIVIDUALS + ENTITIES)."""
    root = ET.fromstring(xml_text)
    rows = []
    for ind in root.iter("INDIVIDUAL"):
        parts = [ind.findtext(t, "") for t in
                 ("FIRST_NAME", "SECOND_NAME", "THIRD_NAME", "FOURTH_NAME")]
        name = " ".join(p for p in parts if p).strip()
        if name:
            rows.append(_row("ONU", "SANCTION", name, entity_type="PF",
                             extra={"dataid": ind.findtext("DATAID", "")}))
    for ent in root.iter("ENTITY"):
        name = (ent.findtext("FIRST_NAME") or "").strip()
        if name:
            rows.append(_row("ONU", "SANCTION", name, entity_type="PJ",
                             extra={"dataid": ent.findtext("DATAID", "")}))
    return rows


def fetch_portal(endpoint: str, api_key: str, max_pages: int = 500) -> list[dict]:
    """Pagina um endpoint da API do Portal da Transparência."""
    out, page = [], 1
    s = requests.Session()
    s.headers["chave-api-dados"] = api_key
    while page <= max_pages:
        r = s.get(f"{PORTAL_BASE}/{endpoint}", params={"pagina": page}, timeout=60)
        r.raise_for_status()
        batch = r.json()
        if not batch:
            break
        out.extend(batch)
        page += 1
    return out


def parse_ceis_cnep(records: list[dict], source: str) -> list[dict]:
    """CEIS/CNEP: sancionado pode ser PF ou PJ; portal traz CPF/CNPJ."""
    rows = []
    for rec in records:
        p = rec.get("pessoa") or rec.get("sancionado") or {}
        name = p.get("nome") or rec.get("nomeSancionado") or ""
        doc = p.get("codigoFormatado") or p.get("cnpjFormatado") or p.get("cpfFormatado")
        d = only_digits(doc or "")
        etype = "PJ" if len(d) == 14 else ("PF" if len(d) == 11 else None)
        if name:
            rows.append(_row(source, "DEBARMENT", name, doc=d or None,
                             entity_type=etype,
                             extra={"tipo_sancao": (rec.get("tipoSancao") or {}).get("descricaoResumida")}))
    return rows


def parse_peps(records: list[dict]) -> list[dict]:
    """PEPs do Portal da Transparência (CPF vem mascarado: usar só p/ nome)."""
    rows = []
    for rec in records:
        name = rec.get("nome") or ""
        if name:
            rows.append(_row("PORTAL_PEP", "PEP", name, entity_type="PF",
                             extra={"funcao": rec.get("descricaoFuncao"),
                                    "orgao": rec.get("nomeOrgao")}))
    return rows
