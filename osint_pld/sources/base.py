"""Contrato de um conector de fonte: fetch() -> list[dict] normalizada.

Cada dict deve conter: name, name_norm e, quando houver: doc, entry_type,
country, program, source_ref, raw.
"""
import httpx

DEFAULT_TIMEOUT = 60.0


def get(url: str, **kw) -> httpx.Response:
    r = httpx.get(url, timeout=DEFAULT_TIMEOUT, follow_redirects=True, **kw)
    r.raise_for_status()
    return r
