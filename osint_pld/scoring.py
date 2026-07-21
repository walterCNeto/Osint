"""Score de risco simples e explicável para a esteira de onboarding.

Regra, não caixa-preta: cada fonte tem um peso e o match_type modula.
Ajuste os pesos à política de apetite de risco da instituição.
"""
SOURCE_WEIGHTS = {
    "OFAC_SDN": 100,   # sanção internacional -> bloqueio
    "UN": 100,
    "EU": 90,
    "CNEP": 70,        # empresas punidas (Lei Anticorrupção)
    "CEIS": 60,        # inidôneas/suspensas
    "CEPIM": 40,       # entidades sem fins lucrativos impedidas
    "LENIENCIA": 50,
    "PEP": 30,         # PEP não é impedimento: gatilho de due diligence reforçada
}
MATCH_FACTOR = {"DOC_EXACT": 1.0, "NAME_EXACT": 0.9, "NAME_FUZZY": 0.6}

DECISION_BANDS = [
    (80, "BLOQUEAR"),           # escalar imediatamente ao compliance
    (50, "DILIGENCIA_REFORCADA"),
    (20, "REVISAO_MANUAL"),
    (0,  "APROVAR"),
]


def risk_score(hits) -> dict:
    score = 0.0
    drivers = []
    for h in hits:
        w = SOURCE_WEIGHTS.get(h.source, 30)
        contrib = w * MATCH_FACTOR[h.match_type] * (h.score / 100.0)
        if contrib > score:
            score = contrib          # max, não soma: evita inflar por duplicidade
        drivers.append({"source": h.source, "match_type": h.match_type,
                        "match_score": h.score, "contribution": round(contrib, 1)})
    decision = next(d for cut, d in DECISION_BANDS if score >= cut)
    return {"risk_score": round(score, 1), "decision": decision, "drivers": drivers}
