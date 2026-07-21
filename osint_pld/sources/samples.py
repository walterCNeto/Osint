"""Gera watchlist sintética para teste ponta a ponta (nenhum dado real).

CPFs/CNPJs abaixo são gerados com dígitos verificadores válidos, mas
aleatórios — não correspondem a pessoas reais.
"""
import random

from .connectors import _row


def _gen_cpf(rng: random.Random) -> str:
    n = [rng.randint(0, 9) for _ in range(9)]
    for i in (9, 10):
        soma = sum(n[j] * ((i + 1) - j) for j in range(i))
        dv = (soma * 10) % 11
        n.append(0 if dv == 10 else dv)
    return "".join(map(str, n))


def _gen_cnpj(rng: random.Random) -> str:
    n = [rng.randint(0, 9) for _ in range(8)] + [0, 0, 0, 1]
    pesos1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    pesos2 = [6] + pesos1
    for pesos in (pesos1, pesos2):
        dv = sum(n[j] * pesos[j] for j in range(len(pesos))) % 11
        n.append(0 if dv < 2 else 11 - dv)
    return "".join(map(str, n))


def build_sample_watchlist(seed: int = 42) -> tuple[list[dict], dict]:
    """Retorna (linhas da watchlist, documentos-chave p/ montar casos de teste)."""
    rng = random.Random(seed)
    cpf_sancao = _gen_cpf(rng)
    cnpj_ceis = _gen_cnpj(rng)

    rows = [
        # Sanções internacionais (normalmente sem CPF/CNPJ)
        _row("OFAC", "SANCTION", "Viktor Anatolyevich Bout", entity_type="PF",
             extra={"program": "SDN"}),
        _row("ONU", "SANCTION", "Al-Qaida in the Islamic Maghreb",
             entity_type="PJ", extra={"regime": "1267"}),
        _row("OFAC", "SANCTION", "Comercial Andina Import Export",
             entity_type="PJ", extra={"program": "SDNT"}),
        # Sanção doméstica fictícia com CPF publicado
        _row("CEIS", "SANCTION", "Joao Carlos Ferreira Lima", doc=cpf_sancao,
             entity_type="PF", extra={"tipo_sancao": "Inidoneidade"}),
        # CEIS/CNEP (impedimento de contratar)
        _row("CEIS", "DEBARMENT", "Construtora Horizonte Azul Ltda",
             doc=cnpj_ceis, entity_type="PJ",
             extra={"tipo_sancao": "Impedimento - Lei do Pregao"}),
        _row("CNEP", "DEBARMENT", "TecnoServ Solucoes em TI Ltda",
             entity_type="PJ", extra={"tipo_sancao": "Lei Anticorrupcao"}),
        # PEPs
        _row("PORTAL_PEP", "PEP", "Maria Aparecida Souza Cardoso",
             entity_type="PF", extra={"funcao": "Deputada Federal"}),
        _row("PORTAL_PEP", "PEP", "Roberto Nascimento Filho",
             entity_type="PF", extra={"funcao": "Secretario Estadual"}),
        # Adverse media fictícia
        _row("MEDIA", "ADVERSE_MEDIA", "Grupo Meridiano Participacoes",
             entity_type="PJ", extra={"tema": "lavagem de dinheiro",
                                      "fonte": "clipping sintetico"}),
    ]
    keys = {"cpf_sancao": cpf_sancao, "cnpj_ceis": cnpj_ceis,
            "cpf_limpo": _gen_cpf(rng), "cnpj_limpo": _gen_cnpj(rng)}
    return rows, keys
