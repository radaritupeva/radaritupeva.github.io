"""Subsídio dos vereadores, como publicado pela Câmara na página "Subsídios de Vereadores e Presidente".

A página traz uma lista Ano / Valor. O Radar copia a lista como está: não calcula reajuste,
não estima valores de anos que a página não traz e não separa vereador de presidente,
porque a página não faz essa separação.
"""
from __future__ import annotations

import html
import re

URL = "https://www.itupeva.sp.leg.br/subsidios.php"
TITULO_NA_FONTE = "Subsídios de Vereadores e Presidente"

# <dt>2023</dt><dd>R$ 10.128,90</dd>
RE_LINHA = re.compile(r"<dt>\s*(?P<ano>(?:19|20)\d\d)\s*</dt>\s*<dd>\s*(?P<valor>R\$\s*\d{1,3}(?:\.\d{3})*,\d{2})\s*</dd>")


class SubsidioInvalido(Exception):
    pass


def ler_subsidios(pagina: str) -> list[dict]:
    """Lista [{'ano', 'valor'}] do ano mais recente para o mais antigo. 'valor' é o texto da página."""
    if TITULO_NA_FONTE not in html.unescape(pagina):
        raise SubsidioInvalido(f"a página não tem o título '{TITULO_NA_FONTE}'")
    linhas = [{"ano": int(m.group("ano")), "valor": " ".join(m.group("valor").split())}
              for m in RE_LINHA.finditer(pagina)]
    if not linhas:
        raise SubsidioInvalido("nenhuma linha Ano / Valor encontrada")
    anos = [x["ano"] for x in linhas]
    if len(set(anos)) != len(anos):
        raise SubsidioInvalido("ano repetido na lista")
    return sorted(linhas, key=lambda x: -x["ano"])


def coletar(cliente, anterior: dict | None, alertas: list[str]) -> dict | None:
    """Lê a página sem cache. Se a leitura falhar, mantém o que foi publicado antes e emite alerta:
    um problema nesta página não deve impedir a atualização de presença, propostas e votos."""
    try:
        valores = ler_subsidios(cliente.html(URL))
    except Exception as e:  # rede, HTTP ou formato
        alertas.append(f"Subsídio: não foi possível ler {URL} ({e}); mantido o valor publicado antes.")
        return anterior
    return {"fonte": URL, "titulo_na_fonte": TITULO_NA_FONTE, "valores": valores}
