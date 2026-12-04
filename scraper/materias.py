"""Extrai, do texto da ata, a matéria principal de um item e o seu autor.

Só atribui autoria quando a ata a escreve logo depois do número da matéria:
  "PROJETO DE MOÇÃO Nº 422, DE AUTORIA DO NOBRE VEREADOR OSVANDO ..."  -> autor da moção
  "EMENDA MODIFICATIVA Nº 01 AO PROJETO DE LEI Nº 1.864, DE AUTORIA DO EXECUTIVO"
      -> o autor citado é o do projeto de lei, não o da emenda: autoria "não informada".
"""
from __future__ import annotations

import re

from classificacao import normalizar, tipo_da_materia

# O "Nº" às vezes falta: "PROJETO DE LEI 1.819".
RE_MATERIA = re.compile(r"PROJETO\s+(?:D[EO]\s+)?[A-ZÀ-Ü ]+?\s*(?:N[º°O.]{1,4}\s*)?(?P<num>\d[\d.]*(?:/\d{4})?)")
# Votação de veto: "AO VETO PARCIAL À REDAÇÃO FINAL DO PROJETO DE LEI 1.819", "AO VETO TOTAL AO PROJETO DE LEI 1.085".
RE_VETO = re.compile(r"\bVETO\s+(?P<alcance>PARCIAL|TOTAL)\b[^.]{0,60}?(?=PROJETO\b)")
RE_AUTORIA = re.compile(r"^\s*,?\s*DE AUTORIA D[OA]S?\s+(?P<autor>.+)$")
# Referências citadas depois da matéria principal: emendas ("DA EMENDA MODIFICATIVA Nº 02") e projetos.
RE_REFERENCIA = re.compile(
    r"(?:PROJETO\s+(?:D[EO]\s+)?)?(?:SUB)?EMENDA(?:\s+[A-ZÀ-Ü]+)?\s*N[º°O.\s]{0,4}[\d.]+"
    r"|PROJETO\s+(?:D[EO]\s+)?[A-ZÀ-Ü ]+?\s*N[º°O.\s]{0,4}[\d.]+(?:/\d{4})?"
)


def tipo_de_autor(autor: str) -> str:
    a = normalizar(autor)
    if re.search(r"VEREADOR(ES|AS)\b|SIGNATARI|SUBSCREVENTE", a):
        return "coletiva"
    if re.match(r"(NOBRE\s+)?VEREADORA?\b", a):
        return "vereador"
    if re.match(r"(SENHOR\s+)?(PREFEITO|EXECUTIVO|PODER EXECUTIVO)", a):
        return "executivo"
    if a.startswith(("COMISSAO", "COMISAO")):
        return "comissao"
    if a.startswith("MESA"):
        return "mesa"
    return "outro"


def nome_do_autor(autor: str) -> str:
    """'NOBRE VEREADORA JU ALBUQUERQUE' -> 'JU ALBUQUERQUE'."""
    return re.sub(r"^(NOBRES?\s+)?VEREADOR(A|ES|AS)?\s+", "", autor.strip())


# " E ", " E VEREADOR ", " E DA NOBRE VEREADORA " entre dois nomes de autores
RE_COAUTOR = re.compile(r"\s+E\s+(?:D[AO]S?\s+)?(?:NOBRES?\s+)?(?:VEREADOR(?:A|ES|AS)?\s+)?", re.I)


def separar_coautores(nomes: str) -> list[str]:
    """'MARCIO GALLO E PRIMO DO HORTÊNSIAS' -> ['MARCIO GALLO', 'PRIMO DO HORTÊNSIAS'].
    'VEREADOR EZEQUIEL ALVES E VEREADOR CHICÃO DO DIRETO' -> ['EZEQUIEL ALVES', 'CHICÃO DO DIRETO']."""
    return [x.strip() for x in RE_COAUTOR.split(nome_do_autor(nomes)) if x.strip()]


def _chave_simples(titulo: str) -> str:
    t = normalizar(titulo)
    t = re.sub(r"^PROJETO\s+(DE\s+)?", "", t)
    t = re.sub(r"(\d)\.(\d)", r"\1\2", t)  # 1.864 == 1864
    t = re.sub(r"\s*(?:\bN[O°º.\s]*|\s)(\d)", r" N \1", t)  # "LEI Nº 1.819" == "LEI 1.819"
    return re.sub(r"\b0+(\d)", r"\1", t)  # Nº 01 == Nº 1


def chave(titulo: str, referencias: list[str] | str | None) -> str:
    """Identifica a mesma matéria em sessões diferentes. Uma emenda (ou subemenda) inclui a cadeia
    de matérias a que se refere, até o primeiro projeto que não é emenda:
    'SUBEMENDA N 1 | EMENDA MODIFICATIVA N 2 | LEI COMPLEMENTAR N 677'."""
    partes = [_chave_simples(titulo)]
    if tipo_da_materia(titulo) == "EMENDA" and referencias:
        for ref in [referencias] if isinstance(referencias, str) else referencias:
            partes.append(_chave_simples(ref))
            if tipo_da_materia(ref if ref.upper().startswith("PROJETO") else f"PROJETO DE {ref}") != "EMENDA":
                break
    return " | ".join(partes)


# Erro de digitação da ata (sessão 255, 24/06/2025): o nome da cidade entrou no meio do título,
# "PROJETO DE EMENDA A LEI - Itupeva -SP ORGÂNICA Nº. 33". Sem isso, a RE_MATERIA não acha o número.
RE_CIDADE_NO_TITULO = re.compile(r"\s-\s*Itupeva\s*-\s*SP\b", re.I)


def materia_do_item(descricao: str) -> dict | None:
    """Matéria principal de um item da Ordem do Dia, com autor quando a ata o informa."""
    descricao = RE_CIDADE_NO_TITULO.sub("", descricao)
    m = RE_MATERIA.search(descricao)
    if not m:
        return None
    titulo = m.group(0).strip()
    veto = RE_VETO.search(descricao)
    if veto and veto.end() == m.start():  # o veto se refere a este projeto
        # O que se vota é o veto do prefeito, não o projeto. O "DE AUTORIA ..." que vem depois é do projeto.
        alcance = veto.group("alcance").lower()
        projeto = titulo[:1] + titulo[1:].lower()
        return {
            "titulo": f"Veto {alcance} ao {projeto}",
            "tipo": "VETO",
            "texto": descricao[veto.start():].strip(),
            "autor_na_ata": "Prefeito (autor do veto)",
            "tipo_de_autor": "executivo",
            "chave": f"VETO {veto.group('alcance')} | {_chave_simples(titulo)}",
        }
    resto = descricao[m.end():]
    autor = None
    a = RE_AUTORIA.match(resto)
    if a:
        bruto = a.group("autor")
        # Autor termina na primeira vírgula, exceto comissões, cujo nome pode ter vírgulas.
        if normalizar(bruto).startswith(("COMISSAO", "COMISAO")):
            autor = re.split(r",?\s+(?:QUE|AO PROJETO)\b", bruto, maxsplit=1)[0]
        else:
            autor = re.split(r",|\s+QUE\s|\s+AO PROJETO", bruto, maxsplit=1)[0]
        autor = autor.strip(" .")
    return {
        "titulo": titulo,
        "tipo": tipo_da_materia(titulo),
        "texto": descricao[m.start():].strip(),
        "autor_na_ata": autor,
        "tipo_de_autor": tipo_de_autor(autor) if autor else "nao_informado",
        "chave": chave(titulo, [r.group(0) for r in RE_REFERENCIA.finditer(resto)]),
    }


# Eleição da Mesa Diretora (ata de 01/01/2025, sessão 241: "ÚNICO ITEM DA ORDEM DO DIA, ELEIÇÃO DA MESA DIRETORA ...").
# Não é matéria legislativa: fica fora das matérias, das votações e de qualquer contagem do Radar, e não gera o
# alerta "matéria não identificada". A regra é estreita de propósito: só o texto do item decide.
RE_ELEICAO_MESA = re.compile(r"\bELEICAO DA MESA\b")


def e_eleicao_da_mesa(descricao: str) -> bool:
    return bool(RE_ELEICAO_MESA.search(normalizar(descricao)))


def separar_autor_adentrado(resto: str, nomes_conhecidos: list[str]) -> tuple[str | None, str]:
    """Na lista de projetos adentrados não há pontuação entre autor e ementa:
    'PREFEITO ALTERA DISPOSITIVOS ...' ou 'VEREADORA JOSI MOURA DENOMINA ...'.
    Separa usando os nomes conhecidos dos vereadores (do mais longo para o mais curto)."""
    r = normalizar(resto)
    m = re.match(r"(SENHOR\s+)?(PREFEITO( MUNICIPAL)?|PODER EXECUTIVO|EXECUTIVO)\s+", r)
    if m:
        return resto[:m.end()].strip(), resto[m.end():].strip()
    m = re.match(r"(NOBRES?\s+)?VEREADOR(A)?\s+", r)
    if m:
        for nome in sorted(nomes_conhecidos, key=len, reverse=True):
            n = normalizar(nome)
            if r[m.end():].startswith(n + " "):
                fim = m.end() + len(n)
                return resto[:fim].strip(), resto[fim:].strip()
    return None, resto.strip()
