"""Entity resolution: match exato por documento + fuzzy por nome."""
from dataclasses import dataclass, asdict

from rapidfuzz import fuzz

from .normalize import normalize_name, only_digits


@dataclass
class Hit:
    source: str
    entry_name: str
    program: str | None
    country: str | None
    match_type: str      # DOC_EXACT | NAME_EXACT | NAME_FUZZY
    score: float         # 0-100
    entry_doc: str | None = None
    source_ref: str | None = None

    def to_dict(self):
        return asdict(self)


def screen(conn, *, doc: str | None = None, name: str | None = None,
           fuzzy_threshold: float = 88.0, max_hits: int = 50) -> list[Hit]:
    hits: list[Hit] = []

    if doc:
        d = only_digits(doc)
        for row in conn.execute("SELECT * FROM list_entries WHERE doc = ?", (d,)):
            hits.append(Hit(row["source"], row["name"], row["program"], row["country"],
                            "DOC_EXACT", 100.0, row["doc"], row["source_ref"]))

    if name:
        q = normalize_name(name)
        if q:
            # exato normalizado primeiro (barato, via índice)
            for row in conn.execute("SELECT * FROM list_entries WHERE name_norm = ?", (q,)):
                hits.append(Hit(row["source"], row["name"], row["program"], row["country"],
                                "NAME_EXACT", 100.0, row["doc"], row["source_ref"]))
            # fuzzy: token_set_ratio tolera ordem e tokens extras
            seen = {(h.source, h.source_ref) for h in hits}
            for row in conn.execute("SELECT * FROM list_entries"):
                key = (row["source"], row["source_ref"])
                if key in seen:
                    continue
                s = fuzz.token_set_ratio(q, row["name_norm"])
                if s >= fuzzy_threshold:
                    hits.append(Hit(row["source"], row["name"], row["program"], row["country"],
                                    "NAME_FUZZY", round(float(s), 1), row["doc"], row["source_ref"]))

    order = {"DOC_EXACT": 0, "NAME_EXACT": 1, "NAME_FUZZY": 2}
    hits.sort(key=lambda h: (order[h.match_type], -h.score))
    return hits[:max_hits]
