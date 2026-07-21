"""Validação de CPF e CNPJ com dígitos verificadores."""
import re


def only_digits(s: str) -> str:
    return re.sub(r"\D", "", s or "")


def valid_cpf(cpf: str) -> bool:
    cpf = only_digits(cpf)
    if len(cpf) != 11 or cpf == cpf[0] * 11:
        return False
    for i in (9, 10):
        soma = sum(int(cpf[j]) * ((i + 1) - j) for j in range(i))
        dv = (soma * 10) % 11
        if dv == 10:
            dv = 0
        if dv != int(cpf[i]):
            return False
    return True


def valid_cnpj(cnpj: str) -> bool:
    cnpj = only_digits(cnpj)
    if len(cnpj) != 14 or cnpj == cnpj[0] * 14:
        return False
    pesos1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    pesos2 = [6] + pesos1
    for pesos, i in ((pesos1, 12), (pesos2, 13)):
        soma = sum(int(cnpj[j]) * pesos[j] for j in range(i))
        dv = soma % 11
        dv = 0 if dv < 2 else 11 - dv
        if dv != int(cnpj[i]):
            return False
    return True


def doc_type(doc: str) -> str | None:
    """Retorna 'CPF', 'CNPJ' ou None se inválido."""
    d = only_digits(doc)
    if len(d) == 11 and valid_cpf(d):
        return "CPF"
    if len(d) == 14 and valid_cnpj(d):
        return "CNPJ"
    return None
