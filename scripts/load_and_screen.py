#!/usr/bin/env python3
"""Carrega a watchlist e roda screening em lote.

Uso:
  # carga sintética + demo
  python scripts/load_and_screen.py --sample

  # carga real (rode na sua rede)
  python scripts/load_and_screen.py --ofac sdn.csv --un consolidated.xml \
      --portal-key SUA_CHAVE

  # screening de um CSV de clientes (colunas: nome,documento)
  python scripts/load_and_screen.py --screen clientes.csv --out resultado.csv
"""
import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from osint_pld.screening import ScreeningEngine
from osint_pld.sources import connectors as C
from osint_pld.sources.samples import build_sample_watchlist
from osint_pld.store import Store


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="osint_pld.db")
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--ofac", help="caminho do sdn.csv baixado")
    ap.add_argument("--un", help="caminho do consolidated.xml baixado")
    ap.add_argument("--portal-key", help="chave da API do Portal da Transparência")
    ap.add_argument("--download", nargs="+", choices=["ceis", "cnep", "pep"],
                    help="baixa dumps de dados abertos (rode na sua rede)")
    ap.add_argument("--ceis-csv", help="dump CEIS (csv ou zip) de dados abertos")
    ap.add_argument("--cnep-csv", help="dump CNEP (csv ou zip) de dados abertos")
    ap.add_argument("--pep-csv", help="dump PEP (csv ou zip) de dados abertos")
    ap.add_argument("--screen", help="CSV de clientes (nome,documento)")
    ap.add_argument("--out", default="resultado_screening.csv")
    args = ap.parse_args()

    store = Store(args.db)

    if args.sample:
        rows, keys = build_sample_watchlist()
        for src in {r["source"] for r in rows}:
            store.clear_source(src)
        store.add_entries(rows)
        print(f"Watchlist sintética carregada: {store.stats()}")
        print(f"Docs de teste: {keys}")

    if args.ofac:
        store.clear_source("OFAC")
        store.add_entries(C.load_ofac_sdn(Path(args.ofac).read_text(encoding="utf-8", errors="ignore")))
    if args.un:
        store.clear_source("ONU")
        store.add_entries(C.load_un_consolidated(Path(args.un).read_text(encoding="utf-8", errors="ignore")))
    if args.portal_key:
        for ep, src in (("ceis", "CEIS"), ("cnep", "CNEP")):
            store.clear_source(src)
            store.add_entries(C.parse_ceis_cnep(C.fetch_portal(ep, args.portal_key), src))
        store.clear_source("PORTAL_PEP")
        store.add_entries(C.parse_peps(C.fetch_portal("peps", args.portal_key)))
    if args.download:
        from osint_pld.sources import opendata as O
        for ds in args.download:
            f = O.download_latest(ds, "data/dumps")
            print(f"Baixado: {f}")
            setattr(args, f"{ds}_csv", str(f))

    if args.ceis_csv or args.cnep_csv or args.pep_csv:
        from osint_pld.sources import opendata as O
        if args.ceis_csv:
            store.clear_source("CEIS")
            store.add_entries(O.parse_ceis_cnep_csv(args.ceis_csv, "CEIS"))
        if args.cnep_csv:
            store.clear_source("CNEP")
            store.add_entries(O.parse_ceis_cnep_csv(args.cnep_csv, "CNEP"))
        if args.pep_csv:
            store.clear_source("PORTAL_PEP")
            store.add_entries(O.parse_pep_csv(args.pep_csv))
        print(f"Watchlist carregada (dados abertos): {store.stats()}")

    if args.ofac or args.un or args.portal_key:
        print(f"Watchlist carregada: {store.stats()}")

    if args.screen:
        engine = ScreeningEngine(store)
        with open(args.screen, newline="", encoding="utf-8") as f:
            clientes = list(csv.DictReader(f))
        with open(args.out, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["nome", "decisao", "n_hits", "top_hit", "fonte", "score"])
            for c in clientes:
                r = engine.screen(c["nome"], c.get("documento"))
                top = r.hits[0] if r.hits else {}
                w.writerow([r.name, r.decision, len(r.hits),
                            top.get("matched_name", ""), top.get("source", ""),
                            top.get("score", "")])
        print(f"Screening de {len(clientes)} clientes gravado em {args.out}")


if __name__ == "__main__":
    main()
