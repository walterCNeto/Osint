"""Conector dos dumps de dados abertos do Portal da Transparência.

Em vez da API paginada (rate limit, chave), consome os arquivos completos:

    CEIS: https://portaldatransparencia.gov.br/download-de-dados/ceis/AAAAMMDD
    CNEP: https://portaldatransparencia.gov.br/download-de-dados/cnep/AAAAMMDD
    PEP:  https://portaldatransparencia.gov.br/download-de-dados/pep/AAAAMM

Cada URL devolve um ZIP com um CSV (ISO-8859-1, separador ';').

Como os nomes de coluna do portal mudam ao longo do tempo, o parser NÃO
depende de posições fixas: detecta as colunas pelo cabeçalho (busca por
"CPF"/"CNPJ", "NOME", "RAZAO SOCIAL", "TIPO DE PESSOA", etc.). Se o layout
mudar de novo, o ajuste tende a ser zero ou mínimo.
"""
import csv
import io
import zipfile
from datetime import date, timedelta
from pathlib import Path

from ..normalize import strip_accents
from ..validators import only_digits
from .connectors import _row

BASE_URL = "https://portaldatransparencia.gov.br/download-de-dados"


# ---------------------------------------------------------------- leitura ---

def _read_csv_any(path: str | Path) -> list[dict]:
    """Lê CSV puro ou ZIP contendo CSV; tenta UTF-8 e cai para Latin-1."""
    path = Path(path)
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as z:
            inner = next(n for n in z.namelist() if n.lower().endswith(".csv"))
            raw = z.read(inner)
    else:
        raw = path.read_bytes()
    for enc in ("utf-8-sig", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    delim = ";" if text.splitlines()[0].count(";") >= text.splitlines()[0].count(",") else ","
    return list(csv.DictReader(io.StringIO(text), delimiter=delim))


def _norm_header(h: str) -> str:
    return strip_accents(h or "").upper().strip()


def _find_col(headers: list[str], *keywords_sets: tuple[str, ...]) -> str | None:
    """Primeira coluna cujo cabeçalho contém TODOS os termos de algum conjunto."""
    for kws in keywords_sets:
        for h in headers:
            hn = _norm_header(h)
            if all(k in hn for k in kws):
                return h
    return None


# ---------------------------------------------------------------- parsers ---

def parse_ceis_cnep_csv(path: str | Path, source: str) -> list[dict]:
    """CEIS/CNEP dados abertos -> linhas da watchlist (categoria DEBARMENT)."""
    records = _read_csv_any(path)
    if not records:
        return []
    headers = list(records[0].keys())
    col_doc = _find_col(headers, ("CPF", "CNPJ"), ("CPF",), ("CNPJ",))
    col_nome = _find_col(headers, ("NOME", "SANCION"), ("RAZAO", "SOCIAL"), ("NOME",))
    col_razao = _find_col(headers, ("RAZAO", "SOCIAL"))
    col_tipo_pessoa = _find_col(headers, ("TIPO", "PESSOA"))
    col_sancao = _find_col(headers, ("TIPO", "SANCAO"), ("CATEGORIA", "SANCAO"))
    col_fim = _find_col(headers, ("DATA", "FINAL"), ("DATA", "FIM"))
    col_orgao = _find_col(headers, ("ORGAO", "SANCIONADOR"))

    rows = []
    for rec in records:
        name = (rec.get(col_nome) or "").strip() if col_nome else ""
        razao = (rec.get(col_razao) or "").strip() if col_razao else ""
        # Razão social da Receita é mais confiável que o nome informado
        best_name = razao or name
        if not best_name:
            continue
        d = only_digits(rec.get(col_doc, "") if col_doc else "")
        if len(d) not in (11, 14):
            d = ""  # docs mascarados/inválidos: mantém entrada só por nome
        tp = _norm_header(rec.get(col_tipo_pessoa, "")) if col_tipo_pessoa else ""
        etype = ("PF" if tp.startswith("F") else "PJ" if tp.startswith("J")
                 else {"11": "PF", "14": "PJ"}.get(str(len(d))))
        rows.append(_row(
            source, "DEBARMENT", best_name, doc=d or None, entity_type=etype,
            extra={
                "nome_alternativo": name if razao and name != razao else None,
                "tipo_sancao": rec.get(col_sancao) if col_sancao else None,
                "data_fim": rec.get(col_fim) if col_fim else None,
                "orgao": rec.get(col_orgao) if col_orgao else None,
            },
        ))
    return rows


def parse_pep_csv(path: str | Path) -> list[dict]:
    """PEP dados abertos -> watchlist. CPF vem mascarado (***XXXXXX**):
    guardamos os 6 dígitos do miolo em extra p/ desempate, nunca como doc."""
    records = _read_csv_any(path)
    if not records:
        return []
    headers = list(records[0].keys())
    col_nome = _find_col(headers, ("NOME", "PEP"), ("NOME",))
    col_cpf = _find_col(headers, ("CPF",))
    col_func = _find_col(headers, ("DESCRICAO", "FUNCAO"), ("FUNCAO",))
    col_orgao = _find_col(headers, ("ORGAO",))
    col_fim = _find_col(headers, ("FIM", "CARENCIA"), ("FIM", "EXERCICIO"))

    rows = []
    for rec in records:
        name = (rec.get(col_nome) or "").strip() if col_nome else ""
        if not name:
            continue
        cpf_masc = (rec.get(col_cpf) or "").strip() if col_cpf else ""
        rows.append(_row(
            "PORTAL_PEP", "PEP", name, entity_type="PF",
            extra={
                "cpf_miolo": only_digits(cpf_masc) or None,  # 6 dígitos centrais
                "funcao": rec.get(col_func) if col_func else None,
                "orgao": rec.get(col_orgao) if col_orgao else None,
                "fim_carencia": rec.get(col_fim) if col_fim else None,
            },
        ))
    return rows


# ------------------------------------------------------------- download -----

def download_urls(ref: date | None = None) -> dict[str, list[str]]:
    """URLs candidatas (o portal publica CEIS/CNEP por dia e PEP por mês;
    nem toda data tem arquivo, então tentamos os últimos dias)."""
    ref = ref or date.today()
    days = [ref - timedelta(days=i) for i in range(0, 7)]
    months, m = [], ref.replace(day=1)
    for _ in range(8):  # PEP é mensal e a publicação pode atrasar
        months.append(m)
        m = (m - timedelta(days=1)).replace(day=1)
    return {
        "ceis": [f"{BASE_URL}/ceis/{d:%Y%m%d}" for d in days],
        "cnep": [f"{BASE_URL}/cnep/{d:%Y%m%d}" for d in days],
        "pep": [f"{BASE_URL}/pep/{d:%Y%m}" for d in months],
    }


def download_latest(dataset: str, dest_dir: str | Path = ".") -> Path:
    """Baixa o dump mais recente disponível (rode na sua rede)."""
    import requests

    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    last_err = None
    for url in download_urls()[dataset]:
        try:
            r = requests.get(url, timeout=120,
                             headers={"User-Agent": "osint-pld/0.1"})
            if r.status_code == 200 and r.content[:2] == b"PK":  # ZIP válido
                out = dest_dir / f"{dataset}_{url.rsplit('/', 1)[-1]}.zip"
                out.write_bytes(r.content)
                return out
            last_err = f"HTTP {r.status_code} em {url}"
        except Exception as e:  # noqa: BLE001
            last_err = str(e)
    raise RuntimeError(f"Nenhum dump de {dataset} encontrado. Último erro: {last_err}")
