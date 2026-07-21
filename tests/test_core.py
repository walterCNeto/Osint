import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from osint_pld.normalize import validate_cpf, validate_cnpj, normalize_name, doc_type
from osint_pld import db as dbm
from osint_pld.matching import screen
from osint_pld.scoring import risk_score

def test_cpf():
    assert validate_cpf("529.982.247-25")       # CPF válido conhecido de teste
    assert not validate_cpf("111.111.111-11")
    assert not validate_cpf("123.456.789-00")

def test_cnpj():
    assert validate_cnpj("11.222.333/0001-81")  # CNPJ de teste com DV correto
    assert not validate_cnpj("11.222.333/0001-99")

def test_normalize():
    assert normalize_name("José da Silva & Cia. Ltda.") == "JOSE SILVA CIA"

def test_screen_and_score(tmp_path):
    conn = dbm.connect(tmp_path / "t.db")
    dbm.replace_source(conn, "CEIS", [{
        "source_ref": "1", "name": "EMPRESA FANTASMA LTDA",
        "name_norm": normalize_name("EMPRESA FANTASMA LTDA"),
        "doc": "11222333000181", "entry_type": "PJ", "program": "Inidoneidade",
    }])
    hits = screen(conn, doc="11.222.333/0001-81")
    assert hits and hits[0].match_type == "DOC_EXACT"
    r = risk_score(hits)
    assert r["decision"] in ("DILIGENCIA_REFORCADA", "BLOQUEAR", "REVISAO_MANUAL")
    hits2 = screen(conn, name="Empresa Fantazma")   # typo -> fuzzy
    assert hits2 and hits2[0].match_type == "NAME_FUZZY"

def test_doc_type():
    assert doc_type("529.982.247-25") == "CPF"
    assert doc_type("11.222.333/0001-81") == "CNPJ"
    assert doc_type("123") is None
