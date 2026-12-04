"""Receitas e despesas da Prefeitura de Itupeva, como informadas ao Tribunal de Contas do Estado (TCE-SP).

Fonte: Portal da Transparência Municipal do TCE-SP, página do município por ano
(https://transparencia.tce.sp.gov.br/municipio/itupeva/<ano>). A página traz os totais do
município e dois arquivos CSV compactados, "Receita Detalhada" e "Despesa Detalhada", com um
registro por lançamento. São 3 a 4 pedidos por ano: a página e os dois arquivos.

O que o Radar faz com os arquivos (cálculo do Radar, sempre rotulado no site):
- soma os lançamentos da Prefeitura (sem a Câmara e sem o Instituto de Previdência);
- agrupa por mês, por área de governo, por grupo de despesa, por modalidade de contratação,
  por receita e por credor;
- confere a soma do município inteiro com os totais que a própria página do TCE mostra.
  Se não bater ao centavo, o ano não é publicado (vale a versão anterior).

Privacidade: pagamentos a pessoas físicas entram só como soma e quantidade, sem nomes.
O histórico (texto livre) de cada despesa não é copiado.

Prefeito e vice-prefeito: nome e foto vêm das páginas oficiais da Prefeitura (título da página
e foto publicada nela), lidas a cada coleta. A foto é copiada e reduzida como as dos vereadores.

Uso:
    python scraper/prefeitura.py            # grava site/dados/prefeitura.json
"""
from __future__ import annotations

import csv
import html
import io
import json
import os
import re
import sys
import urllib.error
import zipfile
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import poc_vereador as sapl  # noqa: E402  (só o Cliente HTTP: User-Agent do projeto e intervalo entre pedidos)
import fotos  # noqa: E402  (redução das fotos oficiais)

SAIDA = sapl.RAIZ / "site" / "dados" / "prefeitura.json"

ANO_INICIAL = 2025  # início do mandato atual do Executivo (2025 a 2028)
MUNICIPIO = "itupeva"
ORGAO = "PREFEITURA MUNICIPAL DE ITUPEVA"
PORTAL = "https://transparencia.tce.sp.gov.br"
PAGINA = PORTAL + "/municipio/{m}/{ano}"
CSV_DESPESAS = PORTAL + "/sites/default/files/csv/despesas-{m}-{ano}.zip"
CSV_RECEITAS = PORTAL + "/sites/default/files/csv/receitas-{m}-{ano}.zip"
CONSULTA_FORNECEDOR = PORTAL + "/municipio/{m}/{ano}/despesas-fornecedor"

# CNPJ do próprio Município: aparece como credor na folha dos servidores (vencimentos, gratificações, 13º).
CNPJ_MUNICIPIO = "45780061000157"

# Grupo de natureza da despesa: 2º dígito do código do elemento (classificação nacional, Portaria
# Interministerial STN/SOF nº 163/2001). Ex.: 31901101 = categoria 3 (corrente), grupo 1 (pessoal).
GRUPOS_NATUREZA = {
    "1": "Pessoal e encargos sociais",
    "2": "Juros e encargos da dívida",
    "3": "Outras despesas correntes",
    "4": "Investimentos",
    "5": "Inversões financeiras",
    "6": "Amortização da dívida",
}

COLUNAS_DESPESAS = {"ds_orgao", "mes_referencia", "tp_despesa", "nr_empenho", "identificador_despesa", "ds_despesa",
                    "vl_despesa", "ds_funcao_governo", "ds_modalidade_lic", "ds_elemento"}
COLUNAS_RECEITAS = {"ds_orgao", "mes_referencia", "ds_subcategoria", "ds_dd2", "vl_arrecadacao"}
EVENTOS = {"Empenhado", "Reforço", "Anulação", "Valor Liquidado", "Valor Pago"}

# Páginas oficiais do Executivo no site da Prefeitura. O título da página traz cargo e nome
# ("Prefeito Rogério Cavalin - Prefeitura de Itupeva").
EXECUTIVO = [
    {"id": "prefeito", "cargo": "Prefeito", "pagina": "https://itupeva.sp.gov.br/secretarias/gabinete-do-prefeito"},
    {"id": "vice-prefeito", "cargo": "Vice-prefeito", "pagina": "https://itupeva.sp.gov.br/secretarias/vice-prefeito"},
]
RE_FOTO_PREFEITURA = re.compile(r"https?://ecrie\.com\.br/sistema/conteudos/imagem/m_\d+_\d+_\d+_\d+\.jpe?g", re.I)

N_CREDORES = 15
N_RECEITAS = 10


class DadosInvalidos(Exception):
    pass


class AnoNaoPublicado(Exception):
    """O TCE ainda não tem arquivo para o ano (por exemplo, nos primeiros dias de janeiro)."""


# --------------------------------------------------------------------------- leitura


def centavos(valor: str) -> int:
    """'1.234.567,89' ou '1234567,89' → 123456789. Aceita negativos (anulações e deduções)."""
    v = valor.strip().replace(".", "").replace(",", ".")
    if not re.fullmatch(r"-?\d+(\.\d{1,2})?", v):
        raise DadosInvalidos(f"valor fora do formato: {valor!r}")
    return int((Decimal(v) * 100).to_integral_value())


def reais(c: int) -> float:
    return round(c / 100, 2)


def sem_codigo(texto: str) -> str:
    """'17215000 - Cota-Parte do ICMS' → 'Cota-Parte do ICMS'."""
    return html.unescape(re.sub(r"^\s*\d+\s*-\s*", "", texto)).strip()


def ler_csv(conteudo_zip: bytes, colunas: set[str]) -> list[dict]:
    with zipfile.ZipFile(io.BytesIO(conteudo_zip)) as z:
        nomes = [n for n in z.namelist() if n.lower().endswith(".csv")]
        if len(nomes) != 1:
            raise DadosInvalidos(f"esperado 1 CSV no arquivo, encontrados {len(nomes)}")
        texto = z.read(nomes[0]).decode("latin-1")
    leitor = csv.DictReader(io.StringIO(texto, newline=""), delimiter=";")
    faltam = colunas - set(leitor.fieldnames or [])
    if faltam:
        raise DadosInvalidos(f"colunas ausentes no CSV: {sorted(faltam)}")
    return list(leitor)


RE_TOTAL = r"{rotulo}:\s*R\$\s*([\d.]+,\d{{2}})"


def ler_pagina(pagina: str) -> dict:
    """Totais do município e data de atualização dos arquivos, como a página do TCE mostra."""
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", pagina)))
    rec = re.search(RE_TOTAL.format(rotulo="Receita Total"), t)
    desp = re.search(RE_TOTAL.format(rotulo="Despesa Total"), t)
    if not rec or not desp:
        raise DadosInvalidos("a página do TCE não traz 'Receita Total' e 'Despesa Total'")
    atual = re.search(r"Despesa Detalhada\s+(\d{2}/\d{2}/\d{4})", t)
    return {"receita_total": centavos(rec.group(1)), "despesa_total": centavos(desp.group(1)),
            "atualizado_em": atual.group(1) if atual else None}


# --------------------------------------------------------------------------- cálculo


def grupo_natureza(elemento: str) -> str:
    cod = elemento.strip()[:2]
    if len(cod) < 2 or cod[1] not in GRUPOS_NATUREZA:
        raise DadosInvalidos(f"elemento de despesa sem grupo conhecido: {elemento!r}")
    return GRUPOS_NATUREZA[cod[1]]


def _ordenar(d: dict[str, dict], chave: str) -> list[dict]:
    return sorted(({"nome": k, **{c: reais(v) for c, v in x.items()}} for k, x in d.items()),
                  key=lambda x: (-x[chave], x["nome"]))


def resumir_despesas(linhas: list[dict]) -> tuple[dict, int]:
    """Resumo das despesas da Prefeitura e, à parte, a despesa empenhada do município inteiro
    (empenhado + reforço − anulação, todos os órgãos), que é o número da página do TCE."""
    empenhada_municipio = 0
    meses = defaultdict(lambda: {"empenhado": 0, "liquidado": 0, "pago": 0})
    funcoes = defaultdict(lambda: {"empenhado": 0, "pago": 0})
    grupos = defaultdict(lambda: {"empenhado": 0, "pago": 0})
    modalidades = defaultdict(lambda: {"empenhado": 0})
    credores: dict[str, dict] = {}
    folha_municipio = 0
    pf = {"pago": 0, "ids": set()}
    outros = {"pago": 0}
    n_prefeitura = 0

    for x in linhas:
        ev = x["tp_despesa"].strip()
        if ev not in EVENTOS:
            raise DadosInvalidos(f"tipo de lançamento desconhecido: {ev!r}")
        v = centavos(x["vl_despesa"])
        sinal = -1 if ev == "Anulação" else 1
        if ev in ("Empenhado", "Reforço", "Anulação"):
            empenhada_municipio += sinal * v
        if x["ds_orgao"].strip() != ORGAO:
            continue
        n_prefeitura += 1
        mes = int(x["mes_referencia"])
        if not 1 <= mes <= 12:
            raise DadosInvalidos(f"mês inválido: {x['mes_referencia']!r}")
        medida = {"Valor Liquidado": "liquidado", "Valor Pago": "pago"}.get(ev, "empenhado")
        v_med = sinal * v
        meses[mes][medida] += v_med
        if medida == "liquidado":
            continue
        funcoes[x["ds_funcao_governo"].strip() or "Não informada"][medida] += v_med
        grupos[grupo_natureza(x["ds_elemento"])][medida] += v_med
        if medida == "empenhado":
            modalidades[x["ds_modalidade_lic"].strip() or "Não informada"]["empenhado"] += v_med
            continue
        # pagamentos por credor
        ident = x["identificador_despesa"].strip()
        if ident.startswith("CNPJ"):
            cnpj = re.sub(r"\D", "", ident.rsplit("-", 1)[-1])
            if cnpj == CNPJ_MUNICIPIO:
                folha_municipio += v
            else:
                c = credores.setdefault(cnpj, {"nome": x["ds_despesa"].strip(), "pago": 0})
                c["pago"] += v
        elif ident.startswith("PESSOA F"):
            pf["pago"] += v
            pf["ids"].add(ident)
        else:
            outros["pago"] += v

    if not n_prefeitura:
        raise AnoNaoPublicado("nenhum lançamento da Prefeitura no arquivo de despesas")

    lista = sorted(credores.items(), key=lambda kv: (-kv[1]["pago"], kv[1]["nome"]))
    principais = [{"nome": c["nome"], "cnpj": cnpj, "pago": reais(c["pago"])} for cnpj, c in lista[:N_CREDORES]]
    resto = lista[N_CREDORES:]
    total = {k: sum(m[k] for m in meses.values()) for k in ("empenhado", "liquidado", "pago")}
    return {
        "lancamentos": n_prefeitura,
        "total": {k: reais(v) for k, v in total.items()},
        "por_mes": [{"mes": m, **{k: reais(v) for k, v in meses[m].items()}} for m in sorted(meses)],
        "por_funcao": _ordenar(funcoes, "pago"),
        "por_grupo": _ordenar(grupos, "pago"),
        "por_modalidade": _ordenar(modalidades, "empenhado"),
        "credores": {
            "principais": principais,
            "demais_pj": {"quantidade": len(resto), "pago": reais(sum(c["pago"] for _, c in resto))},
            "folha_municipio": reais(folha_municipio),
            "pessoas_fisicas": {"quantidade": len(pf["ids"]), "pago": reais(pf["pago"])},
            "outros": reais(outros["pago"]),
        },
    }, empenhada_municipio


def resumir_receitas(linhas: list[dict]) -> tuple[dict, int]:
    """Resumo das receitas da Prefeitura e, à parte, a soma do município inteiro (número da página do TCE)."""
    total_municipio = 0
    meses = defaultdict(int)
    tipos = defaultdict(int)
    receitas = defaultdict(int)
    for x in linhas:
        v = centavos(x["vl_arrecadacao"])
        total_municipio += v
        if x["ds_orgao"].strip() != ORGAO:
            continue
        mes = int(x["mes_referencia"])
        if not 1 <= mes <= 12:
            raise DadosInvalidos(f"mês inválido: {x['mes_referencia']!r}")
        meses[mes] += v
        tipos[sem_codigo(x["ds_subcategoria"]) or "Não informada"] += v
        receitas[sem_codigo(x["ds_dd2"]) or "Não informada"] += v
    if not meses:
        raise AnoNaoPublicado("nenhum lançamento da Prefeitura no arquivo de receitas")
    lista = sorted(receitas.items(), key=lambda kv: (-kv[1], kv[0]))
    return {
        "total": reais(sum(meses.values())),
        "por_mes": [{"mes": m, "arrecadado": reais(meses[m])} for m in sorted(meses)],
        "por_tipo": [{"nome": k, "arrecadado": reais(v)} for k, v in sorted(tipos.items(), key=lambda kv: (-kv[1], kv[0]))],
        "principais": [{"nome": k, "arrecadado": reais(v)} for k, v in lista[:N_RECEITAS]],
        "demais": {"quantidade": len(lista) - N_RECEITAS if len(lista) > N_RECEITAS else 0,
                   "arrecadado": reais(sum(v for _, v in lista[N_RECEITAS:]))},
    }, total_municipio


def resumir_ano(ano: int, pagina: str, zip_despesas: bytes, zip_receitas: bytes) -> dict:
    tce = ler_pagina(pagina)
    despesas, empenhada_municipio = resumir_despesas(ler_csv(zip_despesas, COLUNAS_DESPESAS))
    receitas, receita_municipio = resumir_receitas(ler_csv(zip_receitas, COLUNAS_RECEITAS))
    # Conferência com os totais da própria página do TCE (município inteiro), ao centavo.
    if receita_municipio != tce["receita_total"]:
        raise DadosInvalidos(f"{ano}: soma das receitas ({reais(receita_municipio)}) difere do total do TCE "
                             f"({reais(tce['receita_total'])})")
    if empenhada_municipio != tce["despesa_total"]:
        raise DadosInvalidos(f"{ano}: soma da despesa empenhada ({reais(empenhada_municipio)}) difere do total "
                             f"do TCE ({reais(tce['despesa_total'])})")
    meses = sorted({m["mes"] for m in despesas["por_mes"]} | {m["mes"] for m in receitas["por_mes"]})
    return {
        "ano": ano,
        "meses": meses,
        "fonte": {
            "pagina": PAGINA.format(m=MUNICIPIO, ano=ano),
            "despesas": CSV_DESPESAS.format(m=MUNICIPIO, ano=ano),
            "receitas": CSV_RECEITAS.format(m=MUNICIPIO, ano=ano),
            "fornecedores": CONSULTA_FORNECEDOR.format(m=MUNICIPIO, ano=ano),
            "atualizado_em": tce["atualizado_em"],
        },
        "conferencia": {"receita_municipio": reais(tce["receita_total"]),
                        "despesa_empenhada_municipio": reais(tce["despesa_total"]), "confere": True},
        "receitas": receitas,
        "despesas": despesas,
    }


# --------------------------------------------------------------------------- prefeito e vice


def ler_pagina_executivo(pagina: str, cargo: str) -> dict:
    """Nome (do título da página, sem o cargo) e endereço da foto publicada na página."""
    titulo = re.search(r"<title>(.*?)</title>", pagina, re.S | re.I)
    texto = html.unescape(titulo.group(1)).strip() if titulo else ""
    texto = re.sub(r"\s*-\s*Prefeitura de Itupeva\s*$", "", texto, flags=re.I)
    if not texto.lower().startswith(cargo.lower() + " "):
        raise DadosInvalidos(f"o título da página não começa com '{cargo}': {texto!r}")
    nome = texto[len(cargo):].strip()
    fotos_na_pagina = sorted(set(RE_FOTO_PREFEITURA.findall(pagina)))
    if len(fotos_na_pagina) != 1:
        raise DadosInvalidos(f"esperada 1 foto na página, encontradas {len(fotos_na_pagina)}")
    return {"nome": nome, "foto_url": fotos_na_pagina[0]}


def coletar_executivo(cliente, anterior: list | None, alertas: list[str]) -> list[dict]:
    """Prefeito e vice. Uma página com problema mantém o que foi publicado antes, com alerta."""
    antes = {x["id"]: x for x in (anterior or [])}
    saida = []
    for e in EXECUTIVO:
        try:
            lido = ler_pagina_executivo(cliente.html(e["pagina"]), e["cargo"])
            fotos.PASTA.mkdir(parents=True, exist_ok=True)
            destino = fotos.PASTA / f"executivo-{e['id']}.jpg"
            dados = fotos.reduzir(cliente.get(lido["foto_url"]))
            if not destino.exists() or destino.read_bytes() != dados:
                destino.write_bytes(dados)
            saida.append({"id": e["id"], "cargo": e["cargo"], "nome": lido["nome"], "fonte": e["pagina"],
                          "foto": {"arquivo": f"fotos/{destino.name}", "fonte": lido["foto_url"]}})
        except Exception as ex:  # rede, HTTP, formato da página ou imagem
            if e["id"] in antes:
                alertas.append(f"{e['cargo']}: não foi possível ler {e['pagina']} ({ex}); mantido o que foi publicado antes.")
                saida.append(antes[e["id"]])
            else:
                alertas.append(f"{e['cargo']}: não foi possível ler {e['pagina']} ({ex}); o card não aparece.")
    return saida


# --------------------------------------------------------------------------- coleta


def baixar_ano(cliente, ano: int) -> dict:
    try:
        pagina = cliente.html(PAGINA.format(m=MUNICIPIO, ano=ano))
        zd = cliente.get(CSV_DESPESAS.format(m=MUNICIPIO, ano=ano))
        zr = cliente.get(CSV_RECEITAS.format(m=MUNICIPIO, ano=ano))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise AnoNaoPublicado(f"arquivo não encontrado ({e.url})") from e
        raise
    return resumir_ano(ano, pagina, zd, zr)


def coletar(cliente, anterior: dict | None, hoje: date, alertas: list[str]) -> dict:
    """Um ano com problema mantém a versão publicada antes (com alerta) e não impede os demais.
    Um ano que já estava no site não pode perder meses: se perder, também fica a versão anterior."""
    antes = {a["ano"]: a for a in (anterior or {}).get("anos", [])}
    anos = []
    for ano in range(hoje.year, ANO_INICIAL - 1, -1):
        try:
            novo = baixar_ano(cliente, ano)
            if ano in antes and len(novo["meses"]) < len(antes[ano]["meses"]):
                raise DadosInvalidos(f"{ano}: {len(novo['meses'])} meses com dados, antes eram "
                                     f"{len(antes[ano]['meses'])}")
            anos.append(novo)
        except AnoNaoPublicado as e:
            if ano in antes:
                alertas.append(f"Prefeitura {ano}: {e}; mantidos os dados publicados antes.")
                anos.append(antes[ano])
            # sem versão anterior: o ano ainda não começou na fonte e simplesmente não aparece
        except Exception as e:  # rede, formato ou conferência
            if ano not in antes:
                raise DadosInvalidos(f"Prefeitura {ano}: {e}") from e
            alertas.append(f"Prefeitura {ano}: {e}; mantidos os dados publicados antes.")
            anos.append(antes[ano])
    if not anos:
        raise DadosInvalidos("nenhum ano com dados da Prefeitura")
    return {
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "orgao": ORGAO,
        "ano_inicial": ANO_INICIAL,
        "portal": PORTAL + f"/municipio/{MUNICIPIO}",
        "anos": anos,
        "alertas": alertas,
    }


def main() -> int:
    anterior = json.loads(SAIDA.read_text(encoding="utf-8")) if SAIDA.exists() else None
    alertas: list[str] = []
    cliente = sapl.Cliente(usar_cache=False)
    try:
        dados = coletar(cliente, anterior, date.today(), alertas)
    except Exception as e:
        print(f"ERRO: site/dados/prefeitura.json NÃO foi alterado. {e}", file=sys.stderr)
        return 1
    dados["executivo"] = coletar_executivo(cliente, (anterior or {}).get("executivo"), alertas)
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    no_github = os.environ.get("GITHUB_ACTIONS") == "true"
    for a in dados["anos"]:
        meses = a["meses"]
        print(f"{a['ano']}: meses {meses[0]} a {meses[-1]}, receita R$ {a['receitas']['total']:,.2f}, "
              f"despesa paga R$ {a['despesas']['total']['pago']:,.2f} (conferido com o TCE)")
    for a in alertas:
        print(f"::warning title=Alerta da Prefeitura::{a}" if no_github else f"  alerta: {a}")
    print(f"gravado em {SAIDA} ({SAIDA.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
