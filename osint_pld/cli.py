"""CLI: atualização das fontes e screening unitário/lote.

Exemplos:
  python -m osint_pld.cli update ofac
  python -m osint_pld.cli update un
  python -m osint_pld.cli update ceis   (requer PORTAL_TRANSPARENCIA_KEY)
  python -m osint_pld.cli screen --doc 12345678909 --name "FULANO DE TAL" --operator walter
  python -m osint_pld.cli screen-batch clientes.csv --operator walter
     (CSV com colunas: doc,nome)
"""
import csv
import json
import sys
from pathlib import Path

import typer

from . import db as dbm
from .matching import screen as do_screen
from .normalize import doc_type
from .scoring import risk_score
from .sources import eu, ofac, transparencia, un

app = typer.Typer(add_completion=False)
DB = "data/osint_pld.db"
LEGAL_BASIS_DEFAULT = "consentimento_titular"  # ajuste: 'obrigacao_legal_circ_3978' em produção


@app.command()
def update(source: str, csv_path: str = typer.Option(None, help="CSV local (fontes que suportam)")):
    """Recarrega uma fonte: ofac | un | eu | ceis | cnep | cepim | leniencia | pep"""
    conn = dbm.connect(DB)
    s = source.lower()
    if s == "ofac":
        rows, tag = ofac.fetch(), "OFAC_SDN"
    elif s == "un":
        rows, tag = un.fetch(), "UN"
    elif s == "eu":
        rows, tag = eu.fetch(path=csv_path), "EU"
    elif s in ("ceis", "cnep", "cepim", "leniencia", "pep"):
        tag = s.upper()
        rows = transparencia.fetch(tag)
    else:
        typer.echo(f"fonte desconhecida: {source}", err=True)
        raise typer.Exit(1)
    n = dbm.replace_source(conn, tag, rows)
    typer.echo(f"{tag}: {n} registros carregados")


@app.command("load-csv")
def load_csv_cmd(source: str, path: str, name_col: str,
                 doc_col: str = None, program_col: str = None,
                 delimiter: str = ";", encoding: str = "latin-1"):
    """Carrega dump CSV de dados abertos (ex.: CEIS baixado do Portal)."""
    conn = dbm.connect(DB)
    rows = transparencia.load_csv(source.upper(), path, name_col, doc_col, program_col,
                                  delimiter, encoding)
    n = dbm.replace_source(conn, source.upper(), rows)
    typer.echo(f"{source.upper()}: {n} registros carregados de {path}")


@app.command()
def screen(doc: str = typer.Option(None), name: str = typer.Option(None),
           operator: str = typer.Option("cli"),
           legal_basis: str = typer.Option(LEGAL_BASIS_DEFAULT),
           threshold: float = typer.Option(88.0, help="corte do fuzzy match (0-100)")):
    """Consulta unitária. Sempre registra na trilha de auditoria."""
    if not doc and not name:
        typer.echo("informe --doc e/ou --name", err=True)
        raise typer.Exit(1)
    if doc and not doc_type(doc):
        typer.echo(f"atenção: '{doc}' não é CPF/CNPJ válido (dígito verificador)", err=True)
    conn = dbm.connect(DB)
    hits = do_screen(conn, doc=doc, name=name, fuzzy_threshold=threshold)
    result = risk_score(hits)
    result["hits"] = [h.to_dict() for h in hits]
    dbm.log_screening(conn, operator, doc, name, legal_basis, result["hits"])
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@app.command("screen-batch")
def screen_batch(path: str, operator: str = typer.Option("cli"),
                 legal_basis: str = typer.Option(LEGAL_BASIS_DEFAULT),
                 threshold: float = typer.Option(88.0),
                 out: str = typer.Option("data/screening_result.csv")):
    """Lote a partir de CSV com colunas: doc,nome (para os seus CPFs/CNPJs de teste)."""
    conn = dbm.connect(DB)
    results = []
    with open(path, newline="", encoding="utf-8") as f:
        for rec in csv.DictReader(f):
            doc = (rec.get("doc") or "").strip() or None
            name = (rec.get("nome") or rec.get("name") or "").strip() or None
            hits = do_screen(conn, doc=doc, name=name, fuzzy_threshold=threshold)
            r = risk_score(hits)
            dbm.log_screening(conn, operator, doc, name, legal_basis,
                              [h.to_dict() for h in hits])
            results.append({
                "doc": doc or "", "nome": name or "",
                "doc_valido": doc_type(doc) or "" if doc else "",
                "risk_score": r["risk_score"], "decision": r["decision"],
                "n_hits": len(hits),
                "top_hit": f"{hits[0].source}:{hits[0].entry_name}" if hits else "",
            })
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0].keys()) if results else
                           ["doc", "nome", "doc_valido", "risk_score", "decision", "n_hits", "top_hit"])
        w.writeheader()
        w.writerows(results)
    typer.echo(f"{len(results)} registros triados -> {out}")


@app.command()
def status():
    """Mostra última carga de cada fonte."""
    conn = dbm.connect(DB)
    for row in conn.execute(
        """SELECT source, MAX(finished_at) AS last_run, rows_loaded
           FROM source_runs GROUP BY source ORDER BY source"""):
        typer.echo(f"{row['source']:12s} {row['last_run']}  {row['rows_loaded']} registros")
    total = conn.execute("SELECT COUNT(*) c FROM list_entries").fetchone()["c"]
    typer.echo(f"total na base: {total}")


if __name__ == "__main__":
    app()
