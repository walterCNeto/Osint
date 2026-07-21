"""Motor de screening: match por documento + fuzzy matching de nome.

Regras de decisão (calibráveis em config.yaml):
- Hit por CPF/CNPJ exato em lista de sanção  -> BLOCK
- Hit por nome >= threshold_block em sanção  -> BLOCK (revisão obrigatória)
- Hit em PEP / CEIS / CNEP                   -> ENHANCED_DUE_DILIGENCE
- Hit fuzzy entre threshold_review e block   -> MANUAL_REVIEW
- Sem hits relevantes                        -> APPROVE
"""
from dataclasses import dataclass, field

from rapidfuzz import fuzz, process

from .normalize import normalize_name
from .store import Store
from .validators import doc_type, only_digits

CATEGORY_WEIGHT = {
    "SANCTION": 1.00,
    "DEBARMENT": 0.85,   # CEIS/CNEP
    "PEP": 0.80,
    "ADVERSE_MEDIA": 0.70,
}

# Tokens corporativos genéricos: sozinhos, não sustentam um match por
# token_set ("DISTRIBUIDORA X" vs "DISTRIBUIDORA Y" não é a mesma empresa).
GENERIC_TOKENS = {
    "DISTRIBUIDORA", "CONSTRUTORA", "CONSULTORIA", "COMERCIO", "COMERCIAL",
    "SERVICOS", "SERVICO", "INDUSTRIA", "INDUSTRIAL", "TRANSPORTES",
    "TRANSPORTE", "ENGENHARIA", "EMPREENDIMENTOS", "REPRESENTACOES",
    "ASSESSORIA", "ADMINISTRACAO", "PARTICIPACOES", "INCORPORADORA",
    "IMPORTACAO", "EXPORTACAO", "LOGISTICA", "TECNOLOGIA", "SOLUCOES",
    "GRUPO", "BRASIL", "NACIONAL", "COMPANY", "INTERNATIONAL", "TRADING",
}


@dataclass
class ScreeningResult:
    name: str
    doc: str | None
    doc_valid: bool
    entity_type: str | None
    hits: list[dict] = field(default_factory=list)
    decision: str = "APPROVE"

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "doc_valid": self.doc_valid,
            "entity_type": self.entity_type,
            "decision": self.decision,
            "hits": self.hits,
        }


class ScreeningEngine:
    def __init__(self, store: Store, threshold_review: float = 85.0,
                 threshold_block: float = 95.0, max_candidates: int = 10):
        self.store = store
        self.t_review = threshold_review
        self.t_block = threshold_block
        self.max_candidates = max_candidates

    def screen(self, name: str, doc: str | None = None) -> ScreeningResult:
        d = only_digits(doc) if doc else None
        dtype = doc_type(d) if d else None
        etype = {"CPF": "PF", "CNPJ": "PJ"}.get(dtype) if dtype else None
        res = ScreeningResult(
            name=name, doc=d, doc_valid=bool(dtype) if d else False,
            entity_type=etype,
        )

        # 1) Match determinístico por documento (score 100)
        if d and dtype:
            for row in self.store.by_doc(d):
                res.hits.append(self._hit(row, 100.0, "DOC_EXACT"))

        # 2) Fuzzy matching de nome contra a watchlist
        qn = normalize_name(name, is_company=(etype == "PJ"))
        if qn:
            candidates = self.store.all_names(entity_type=etype)
            choices = {r["id"]: r["name_norm"] for r in candidates}
            by_id = {r["id"]: r for r in candidates}
            already = {h["watchlist_id"] for h in res.hits}
            best: dict[int, float] = {}
            qt = set(qn.split())
            # token_sort: robusto a ordem. token_set (com leve desconto):
            # robusto a nomes parciais ("Viktor Bout" vs nome completo) — mas
            # perigoso com nomes curtos: "MARIA" é subconjunto de qualquer
            # Maria. Por isso ele só vale quando AMBOS os lados têm >=2
            # tokens e o overlap tem ao menos um token não-genérico.
            scorers = [(fuzz.token_sort_ratio, 1.0)]
            if len(qt) >= 2:
                scorers.append((fuzz.token_set_ratio, 0.97))
            for scorer, factor in scorers:
                is_set = scorer is fuzz.token_set_ratio
                for _, score, wid in process.extract(
                    qn, choices, scorer=scorer,
                    limit=self.max_candidates, score_cutoff=self.t_review,
                ):
                    if is_set:
                        ct = set(by_id[wid]["name_norm"].split())
                        if len(ct) < 2 or not ((qt & ct) - GENERIC_TOKENS):
                            continue
                    s = score * factor
                    if s >= self.t_review:
                        best[wid] = max(best.get(wid, 0.0), s)
            for wid, s in best.items():
                if wid not in already:
                    res.hits.append(self._hit(by_id[wid], s, "NAME_FUZZY"))

        res.hits.sort(key=lambda h: h["weighted_score"], reverse=True)
        res.decision = self._decide(res.hits)
        self.store.log_screening(d, name, res.hits, res.decision)
        return res

    def _hit(self, row, score: float, match_type: str) -> dict:
        w = CATEGORY_WEIGHT.get(row["category"], 0.5)
        return {
            "watchlist_id": row["id"],
            "source": row["source"],
            "category": row["category"],
            "matched_name": row["name"],
            "match_type": match_type,
            "score": round(float(score), 1),
            "weighted_score": round(float(score) * w, 1),
        }

    def _decide(self, hits: list[dict]) -> str:
        if not hits:
            return "APPROVE"
        for h in hits:
            if h["category"] == "SANCTION" and (
                h["match_type"] == "DOC_EXACT" or h["score"] >= self.t_block
            ):
                return "BLOCK"
        if any(h["category"] in ("PEP", "DEBARMENT")
               and (h["match_type"] == "DOC_EXACT" or h["score"] >= self.t_block)
               for h in hits):
            return "ENHANCED_DUE_DILIGENCE"
        return "MANUAL_REVIEW"
