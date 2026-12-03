"""Extrai, do texto da ata, a matéria principal de um item e o seu autor.

Só atribui autoria quando a ata a escreve logo depois do número da matéria:
  "PROJETO DE MOÇÃO Nº 422, DE AUTORIA DO NOBRE VEREADOR OSVANDO ..."  -> autor da moção
  "EMENDA MODIFICATIVA Nº 01 AO PROJETO DE LEI Nº 1.864, DE AUTORIA DO EXECUTIVO"
      -> o autor citado é o do projeto de lei, não o da emenda: autoria "não informada".
"""
from __future__ import annotations

import re

from classificacao import normalizar, tipo_da_materia

RE_MATERIA = re.compile(r"PROJETO\s+(?:D[EO]\s+)?[A-ZÀ-Ü ]+?\s*N[º°O.\s]{0,4}(?P<num>[\d.]+(?:/\d{4})?)")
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


def _chave_simples(titulo: str) -> str:
    t = normalizar(titulo)
    t = re.sub(r"^PROJETO\s+(DE\s+)?", "", t)
    t = re.sub(r"(\d)\.(\d)", r"\1\2", t)  # 1.864 == 1864
    t = re.sub(r"\s*N[O°º.\s]*(\d)", r" N \1", t)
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


def materia_do_item(descricao: str) -> dict | None:
    """Matéria principal de um item da Ordem do Dia, com autor quando a ata o informa."""
    m = RE_MATERIA.search(descricao)
    if not m:
        return None
    titulo = m.group(0).strip()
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
