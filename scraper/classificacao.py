"""Classificação das matérias em 5 grupos amigáveis.

Uma única função, `classificar(tipo, texto)`, decide o grupo de TODAS as matérias,
de qualquer autor. Ela não recebe o nome do vereador, então não há como uma regra
valer para um vereador e não para outro.

As regras ficam em `REGRAS`, em ordem: vale a primeira que se aplicar. O mesmo
conteúdo vai para o JSON do site (página "Sobre") e está descrito no README.md.
Mudou uma regra? Atualize também o README.md e tests/test_classificacao.py.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

GRUPOS = [
    {
        "id": "melhorias",
        "nome": "Pedidos de melhoria nos bairros",
        "descricao": "Indicações: pedidos do vereador à Prefeitura, como obras, manutenção, iluminação "
                     "e asfalto. Inclui pedidos que valem para a cidade toda.",
    },
    {
        "id": "perguntas",
        "nome": "Perguntas e cobranças",
        "descricao": "Requerimentos: pedidos de informação ou de providência à Prefeitura e a outros órgãos.",
    },
    {
        "id": "homenagens",
        "nome": "Homenagens",
        "descricao": "Moções de congratulação ou de pesar, títulos de cidadão, nomes de ruas e de prédios "
                     "públicos, datas comemorativas.",
    },
    {
        "id": "leis",
        "nome": "Propostas de lei",
        "descricao": "Projetos de lei, de lei complementar, de decreto legislativo, de resolução e de emenda "
                     "à Lei Orgânica, e emendas a esses projetos.",
    },
    {
        "id": "outros",
        "nome": "Outros",
        "descricao": "O que não se encaixa nos grupos acima, como moções de apoio ou de repúdio e "
                     "requerimentos sobre o andamento das sessões.",
    },
]

# Tipos de matéria reconhecidos (ver tipo_da_materia).
TIPOS = {
    "INDICACAO": "Indicação",
    "REQUERIMENTO": "Requerimento",
    "MOCAO": "Moção",
    "PL": "Projeto de lei",
    "PLC": "Projeto de lei complementar",
    "PDL": "Projeto de decreto legislativo",
    "PR": "Projeto de resolução",
    "ELOM": "Projeto de emenda à Lei Orgânica",
    "EMENDA": "Emenda ou subemenda a projeto",
    "VETO": "Veto do prefeito a projeto aprovado",
    "OUTRO": "Outro tipo",
}
PROJETOS = ("PL", "PLC", "PDL", "PR", "ELOM", "EMENDA", "VETO")

# Padrões aplicados ao texto SEM acentos e em maiúsculas (ver normalizar).
HOMENAGEM_MOCAO = r"CONGRATULA|APLAUSO|LOUVOR|PARABE|PESAR|CONDOLENCIA|HOMENAG|RECONHECIMENTO"
HOMENAGEM_REQUERIMENTO = r"\bVOTOS? DE (PESAR|CONGRATULA|APLAUSO|LOUVOR|RECONHECIMENTO)"
REQUERIMENTO_DE_PLENARIO = (
    r"\b(AO|DO) (EGREGIO )?PLENARIO\b|INCLUSAO .{0,80}\b(PAUTA|ORDEM DO DIA)\b|REGIME DE URGENCIA"
    r"|ADIAMENTO D[AO] (DISCUSSAO|VOTACAO)|RETIRADA D[AO] (PROJETO|PAUTA)"
)
HOMENAGEM_PROJETO = (
    r"TITULO DE CIDADAO|CIDADAO (ITUPEVENSE|HONORARIO|EMERITO)|\bMEDALHA\b|\bCOMENDA\b|HONRA AO MERITO"
    r"|\bDENOMINA\b|\bDA DENOMINACAO\b"
    r"|DENOMINACAO (DE|DA|DO|A|AO) (RUA|AVENIDA|ESTRADA|PRACA|VIA|VIELA|TRAVESSA|ALAMEDA|RODOVIA|PROPRIO"
    r"|ESCOLA|CRECHE|UNIDADE|CENTRO|PARQUE|GINASIO|QUADRA|PONTE|BOSQUE)"
    r"|\bINSTITUI (O|A) (DIA|SEMANA|MES)\b|DATA COMEMORATIVA|CALENDARIO OFICIAL"
)


@dataclass(frozen=True)
class Regra:
    id: str
    grupo: str
    tipos: tuple[str, ...] | None  # None = qualquer tipo
    padrao: str | None             # None = sem condição de texto
    descricao: str


REGRAS: list[Regra] = [
    Regra("R1", "homenagens", ("MOCAO",), HOMENAGEM_MOCAO,
          "Moção de congratulação, aplauso, louvor, pesar, homenagem ou reconhecimento."),
    Regra("R2", "outros", ("MOCAO",), None,
          "Qualquer outra moção (por exemplo, de apoio ou de repúdio)."),
    Regra("R3", "homenagens", ("REQUERIMENTO",), HOMENAGEM_REQUERIMENTO,
          "Requerimento de voto de pesar, congratulação, aplauso, louvor ou reconhecimento."),
    Regra("R4", "outros", ("REQUERIMENTO",), REQUERIMENTO_DE_PLENARIO,
          "Requerimento dirigido ao próprio plenário sobre o andamento da sessão (inclusão na pauta, "
          "urgência, adiamento, retirada)."),
    Regra("R5", "perguntas", ("REQUERIMENTO",), None,
          "Qualquer outro requerimento (pedido de informação ou de providência)."),
    Regra("R6", "melhorias", ("INDICACAO",), None,
          "Toda indicação."),
    Regra("R7", "homenagens", PROJETOS, HOMENAGEM_PROJETO,
          "Projeto, emenda ou veto que concede título de cidadão, medalha ou comenda, dá nome a rua ou prédio "
          "público, ou institui dia, semana ou data comemorativa."),
    Regra("R8", "leis", PROJETOS, None,
          "Qualquer outro projeto de lei, lei complementar, decreto legislativo, resolução, emenda à "
          "Lei Orgânica, emenda a projeto, ou veto a projeto."),
    Regra("R9", "outros", None, None,
          "Tudo o que nenhuma regra anterior classificou."),
]

_COMPILADAS = [(r, re.compile(r.padrao) if r.padrao else None) for r in REGRAS]


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip().upper()


def tipo_da_materia(titulo: str) -> str:
    """Tipo a partir do título como aparece na ata, ex.: 'PROJETO DE LEI COMPLEMENTAR Nº 692'."""
    t = normalizar(titulo)
    if t.startswith("INDICACAO"):
        return "INDICACAO"
    if t.startswith("REQUERIMENTO"):
        return "REQUERIMENTO"
    if t.startswith("VETO"):
        return "VETO"
    t = re.sub(r"^PROJETO\s+(DE\s+)?", "", t)
    if t.startswith("MOCAO"):
        return "MOCAO"
    if t.startswith("EMENDA A LEI ORGANICA"):
        return "ELOM"
    if t.startswith(("EMENDA", "SUBEMENDA", "MODIFICATIVO")):
        return "EMENDA"
    if t.startswith("LEI COMPLEMENTAR"):
        return "PLC"
    if t.startswith("LEI"):
        return "PL"
    if t.startswith("DECRETO LEGISLATIVO"):
        return "PDL"
    if t.startswith("RESOLUCAO"):
        return "PR"
    return "OUTRO"


def classificar(tipo: str, texto: str) -> tuple[str, str]:
    """Devolve (id do grupo, id da regra). Mesma entrada, mesma saída, para qualquer autor."""
    if tipo not in TIPOS:
        raise ValueError(f"tipo desconhecido: {tipo}")
    t = normalizar(texto)
    for regra, padrao in _COMPILADAS:
        if regra.tipos is not None and tipo not in regra.tipos:
            continue
        if padrao is not None and not padrao.search(t):
            continue
        return regra.grupo, regra.id
    raise AssertionError("R9 sempre se aplica")  # inalcançável


def regras_para_json() -> list[dict]:
    return [
        {"id": r.id, "grupo": r.grupo, "tipos": [TIPOS[x] for x in r.tipos] if r.tipos else None,
         "descricao": r.descricao}
        for r in REGRAS
    ]
