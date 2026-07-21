# osint-pld

Base OSINT própria para screening PLD/FT no onboarding: listas de sanções internacionais + listas restritivas nacionais (CGU) + PEP, com entity resolution, score de risco explicável, API REST e trilha de auditoria.

## Instalação

    pip install -r requirements.txt

## Carga das fontes

    # Sanções internacionais (públicas, sem chave)
    python -m osint_pld.cli update ofac
    python -m osint_pld.cli update un

    # CGU / Portal da Transparência (chave gratuita: cadastro no portal)
    export PORTAL_TRANSPARENCIA_KEY=sua_chave
    python -m osint_pld.cli update ceis
    python -m osint_pld.cli update cnep
    python -m osint_pld.cli update cepim
    python -m osint_pld.cli update pep      # grande; alternativa: dump CSV abaixo

    # Alternativa sem API: dumps CSV de dados abertos do Portal
    python -m osint_pld.cli load-csv CEIS ceis.csv --name-col "NOME DO SANCIONADO" --doc-col "CPF OU CNPJ DO SANCIONADO"

    # UE: requer token gratuito do EU FSF; configure EU_CSV_URL em sources/eu.py
    # ou baixe o CSV e rode: python -m osint_pld.cli update eu --csv-path eu_fsf.csv

    python -m osint_pld.cli status

## Screening

    # Unitário
    python -m osint_pld.cli screen --doc 529.982.247-25 --name "Fulano de Tal" --operator walter

    # Lote (seus CPFs/CNPJs com consentimento): CSV com colunas doc,nome
    python -m osint_pld.cli screen-batch exemplo_clientes.csv --operator walter

    # API para a esteira de onboarding
    uvicorn osint_pld.api:app --port 8080
    curl -X POST localhost:8080/screen -H 'Content-Type: application/json' \
         -d '{"doc":"529.982.247-25","name":"Fulano de Tal"}'

Saída: `risk_score` (0–100), `decision` (APROVAR / REVISAO_MANUAL / DILIGENCIA_REFORCADA / BLOQUEAR) e `hits` com fonte, tipo de match e score — sempre explicável, nunca caixa-preta.

## Arquitetura

    sources/   conectores (OFAC, ONU, UE, CEIS, CNEP, CEPIM, Leniência, PEP)
    db.py      SQLite: list_entries, source_runs, screening_log (auditoria)
    normalize  validação de DV de CPF/CNPJ, normalização de nomes
    matching   DOC_EXACT -> NAME_EXACT -> NAME_FUZZY (rapidfuzz token_set_ratio)
    scoring    pesos por fonte x fator do tipo de match; decisão por faixas

Pesos e faixas em `scoring.py` são política, não estatística — calibre com o compliance. PEP entra como gatilho de diligência reforçada, não impedimento (Circular BCB 3.978, art. 27).

## Governança LGPD (leia antes de rodar em produção)

- **Base legal**: para teste com titulares que deram consentimento, registre `legal_basis=consentimento_titular` (default do CLI). Em produção bancária, a base é cumprimento de obrigação legal/regulatória (Lei 9.613 + Circular 3.978) — ajuste o default.
- **Trilha de auditoria**: toda consulta grava operador, base legal e resultado em `screening_log`. Defina política de retenção (PLD exige guarda; LGPD exige prazo definido — documente).
- **Minimização**: a base só guarda o que a fonte pública publica. A API de PEP retorna CPF mascarado — o conector descarta o dado incompleto em vez de armazenar parcial.
- **Decisão automatizada**: `BLOQUEAR` deve escalar para revisão humana do compliance, não recusar automaticamente o cliente (LGPD art. 20).
- **Fontes**: todas públicas e oficiais. Se acoplar adverse media depois, documente fonte, data de captura e mantenha revisão humana obrigatória para qualquer hit.

## Roadmap sugerido

1. QSA via dados abertos do CNPJ (Receita) para expandir screening a sócios e beneficiários finais
2. Rescreening periódico da carteira (job diário sobre `screening_log`)
3. Adverse media com NLP (a etapa mais sensível — deixar por último)

## Dados abertos (recomendado para a carga)
Sem chave, sem rate limit — dumps completos do Portal da Transparência:
```bash
# baixa os dumps mais recentes e já carrega
python scripts/load_and_screen.py --download ceis cnep pep

# ou aponta para arquivos já baixados (csv ou zip)
python scripts/load_and_screen.py --ceis-csv ceis.zip --cnep-csv cnep.zip --pep-csv pep.zip
```
O parser detecta colunas pelo cabeçalho (não por posição), tolerando
mudanças de layout do portal. Deixe a API com chave só para consultas pontuais.
