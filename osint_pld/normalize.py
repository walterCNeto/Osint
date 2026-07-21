"""Normalização de nomes e validação de CPF/CNPJ."""
import re
import unicodedata

_STOPWORDS = {"de", "da", "do", "dos", "das", "e"}
_LEGAL_SUFFIXES = {"ltda", "sa", "s/a", "me", "epp", "eireli", "sociedade", "anonima", "limitada"}


def strip_accents(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)
    )


def normalize_name(name: str, is_company: bool = False,
                   drop_legal_suffixes: bool = True) -> str:
    """Nome em caixa alta, sem acentos, sem pontuação, sem sufixos societários.

    Aceita `is_company` (interface dos conectores) e `drop_legal_suffixes`
    (interface legada); remover sufixo societário é inócuo para nomes de PF.
    """
    drop = drop_legal_suffixes or is_company
    name = strip_accents(name or "").upper()
    name = re.sub(r"[^A-Z0-9 ]+", " ", name)
    tokens = [t for t in name.split() if t.lower() not in _STOPWORDS]
    if drop:
        tokens = [t for t in tokens if t.lower() not in _LEGAL_SUFFIXES]
    return " ".join(tokens)


def only_digits(doc: str) -> str:
    return re.sub(r"\D", "", doc or "")


def validate_cpf(cpf: str) -> bool:
    cpf = only_digits(cpf)
    if len(cpf) != 11 or cpf == cpf[0] * 11:
        return False
    for i in (9, 10):
        s = sum(int(cpf[j]) * ((i + 1) - j) for j in range(i))
        d = (s * 10) % 11
        if d == 10:
            d = 0
        if d != int(cpf[i]):
            return False
    return True


def validate_cnpj(cnpj: str) -> bool:
    cnpj = only_digits(cnpj)
    if len(cnpj) != 14 or cnpj == cnpj[0] * 14:
        return False
    w1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    w2 = [6] + w1
    for weights, i in ((w1, 12), (w2, 13)):
        s = sum(int(cnpj[j]) * weights[j] for j in range(i))
        d = s % 11
        d = 0 if d < 2 else 11 - d
        if d != int(cnpj[i]):
            return False
    return True


def doc_type(doc: str) -> str | None:
    d = only_digits(doc)
    if len(d) == 11 and validate_cpf(d):
        return "CPF"
    if len(d) == 14 and validate_cnpj(d):
        return "CNPJ"
    return None
