"""Prova de conceito: baixa dados oficiais de UM vereador da Câmara de Itupeva/SP.

Fontes (todas oficiais, publicadas pela própria Câmara):
  * SAPL 2.x (http://sapl.itupeva.sp.leg.br/sapl): lista de parlamentares, nome
    completo, sessões plenárias e lista de presença estruturada por sessão.
  * Ata de cada sessão (PDF no próprio SAPL): indicações lidas, requerimentos
    votados e votações nominais da Ordem do Dia.

O SAPL de Itupeva não tem API REST, a pesquisa de matérias está desativada
(HTTP 503) e o cadastro de matérias parou em 2021. Por isso propostas e votos
vêm do texto das atas.

Uso:
    python scraper/poc_vereador.py --vereador "Josi Moura" --sessoes 6
    python scraper/poc_vereador.py --listar

Saída: JSON em dados/poc/<vereador>.json. Todo item traz a URL da fonte oficial.
Código de saída diferente de zero quando a coleta falha na validação.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import html
import io
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from pypdf import PdfReader

BASE = "http://sapl.itupeva.sp.leg.br/sapl"
USER_AGENT = "RadarItupeva/0.1 (projeto civico sem fins lucrativos; dados publicos)"
ATRASO_ENTRE_REQUISICOES = 1.0  # segundos; respeitar o servidor da Câmara
RAIZ = Path(__file__).resolve().parent.parent
CACHE = RAIZ / ".cache" / "sapl"
TIPOS_DELIBERATIVOS = {"ORDINARIA", "EXTRAORDINARIA"}


class ColetaInvalida(Exception):
    """Dado inesperado: a coleta deve parar sem gerar saída."""


# --------------------------------------------------------------------------- HTTP


class Cliente:
    def __init__(self, usar_cache: bool = True):
        self.usar_cache = usar_cache
        self._ultima = 0.0
        CACHE.mkdir(parents=True, exist_ok=True)

    def get(self, url: str, tentativas: int = 3) -> bytes:
        arq = CACHE / hashlib.sha1(url.encode()).hexdigest()
        if self.usar_cache and arq.exists():
            return arq.read_bytes()
        for n in range(tentativas):
            espera = ATRASO_ENTRE_REQUISICOES - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=60) as r:
                    dados = r.read()
                arq.write_bytes(dados)
                return dados
            except urllib.error.HTTPError as e:
                if e.code in (502, 503, 504) and n < tentativas - 1:
                    time.sleep(5 * (n + 1))
                    continue
                raise
        raise RuntimeError("inalcançável")

    def html(self, url: str) -> str:
        return decodificar(self.get(url))


def decodificar(raw: bytes) -> str:
    """O SAPL declara ISO-8859-15, mas alguns trechos do template vêm em UTF-8."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        s = raw.decode("iso-8859-15")
        # conserta mojibake (UTF-8 lido como Latin-1), ex.: "OrdinÃ¡ria"
        return re.sub(
            r"[\xc2-\xc3][\x80-\xbf]",
            lambda m: m.group().encode("latin-1").decode("utf-8", errors="replace"),
            s,
        )


def texto(h: str) -> str:
    h = re.sub(r"(?is)<(script|style).*?</\1>", " ", h)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def norm(s: str) -> str:
    """Maiúsculas, sem acentos, espaços simples: para comparar nomes."""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip().upper()


# --------------------------------------------------------------------------- SAPL (HTML)


@dataclass
class Parlamentar:
    cod: int
    nome: str
    partido: str
    ativo: bool
    nome_completo: str = ""
    url: str = ""

    def apelidos(self) -> list[str]:
        return [norm(x) for x in (self.nome, self.nome_completo) if x]


def listar_parlamentares(c: Cliente) -> list[Parlamentar]:
    url = f"{BASE}/consultas/parlamentar/parlamentar_index_html"
    h = c.html(url)
    linhas = re.findall(
        r'cod_parlamentar=(\d+)"><b>(.*?)</b></a></td>\s*<td[^>]*>(.*?)</td>\s*<td[^>]*>(.*?)</td>',
        h,
        re.S,
    )
    ps = [
        Parlamentar(int(cod), texto(nome), texto(partido), texto(ativo).upper() == "SIM")
        for cod, nome, partido, ativo in linhas
    ]
    if len(ps) < 9:  # Itupeva tem 13 cadeiras
        raise ColetaInvalida(f"lista de parlamentares com só {len(ps)} nomes em {url}")
    return ps


def completar_parlamentar(c: Cliente, p: Parlamentar) -> None:
    p.url = f"{BASE}/consultas/parlamentar/parlamentar_mostrar_proc?cod_parlamentar={p.cod}"
    m = re.search(r"Nome Completo:\s*<b>(.*?)</b>", c.html(p.url), re.S)
    if not m:
        raise ColetaInvalida(f"nome completo não encontrado em {p.url}")
    p.nome_completo = texto(m.group(1))


@dataclass
class Sessao:
    cod: int
    data: str  # DD/MM/AAAA
    url: str
    titulo: str = ""
    tipo: str = ""
    presentes: list[str] = field(default_factory=list)  # "Nome/Partido"
    ata_url: str | None = None


def listar_datas_sessoes(c: Cliente) -> list[str]:
    h = c.html(f"{BASE}/consultas/sessao_plenaria/sessao_plenaria_index_html")
    sel = re.search(r'<select id="lst_dat_sessao".*?</select>', h, re.S)
    if not sel:
        raise ColetaInvalida("seletor de datas de sessão não encontrado")
    datas = re.findall(r'value="(\d{2}/\d{2}/\d{4})"', sel.group())
    if not datas:
        raise ColetaInvalida("nenhuma data de sessão listada")
    return datas  # mais recente primeiro


def sessoes_na_data(c: Cliente, data: str) -> list[Sessao]:
    base = f"{BASE}/consultas/sessao_plenaria/"
    h = c.html(f"{base}index_html?dat_sessao_sel={data}")
    out = []
    for q in dict.fromkeys(re.findall(r'href="agenda_sessao_plen_mostrar_proc\?([^"]+)"', h)):
        q = html.unescape(q)
        cod = int(re.search(r"cod_sessao_plen=(\d+)", q).group(1))
        out.append(Sessao(cod, data, f"{base}agenda_sessao_plen_mostrar_proc?{q}"))
    return out


def detalhar_sessao(c: Cliente, s: Sessao) -> None:
    h = c.html(s.url)
    m = re.search(r'<h3 align="center">(.*?)</h3>', h, re.S)
    s.titulo = texto(m.group(1)) if m else ""
    m = re.search(r"Tipo da Sess.o:\s*</b>(.*?)</td>", h, re.S)
    s.tipo = texto(m.group(1)) if m else ""
    m = re.search(r"Lista de Presen(?:&ccedil;|ç)a na Sess(?:&atilde;|ã)o</legend>(.*?)</fieldset>", h, re.S)
    if not m:
        raise ColetaInvalida(f"bloco de presença ausente em {s.url}")
    s.presentes = [texto(x) for x in re.findall(r'<td class="texto"[^>]*>(.*?)</td>', m.group(1), re.S)]
    m = re.search(r'href="([^"]*sapl_documentos/ata_sessao/[^"]+)"', h)
    s.ata_url = m.group(1) if m else None


# --------------------------------------------------------------------------- Ata (PDF)


def texto_da_ata(c: Cliente, url: str) -> str:
    leitor = PdfReader(io.BytesIO(c.get(url)))
    t = "\n".join(p.extract_text() or "" for p in leitor.pages)
    t = re.sub(r"www\.itupeva\.sp\.leg\.br.*?CEP\s*13295-\d{3}", " ", t, flags=re.S)  # cabeçalho
    t = t.replace("\u2013", "-").replace("\u2014", "-")
    return re.sub(r"\s+", " ", t).strip()


RE_GRUPO_IND = re.compile(
    r"INDICA[CÇ](?:[OÕ]ES|[AÃ]O):\s*(?P<nums>[\d\sAE,]+?)\.\s*AUTORIA:\s*(?P<autor>.+?)\s*\bM?INDICAM?:"
    r"(?P<corpo>.*?)(?=INDICA[CÇ](?:[OÕ]ES|[AÃ]O):|\b[OA] PRESIDENTE:|\b(?:A SECRET[AÁ]RIA|O SECRET[AÁ]RIO):|$)"
)
RE_REQ = re.compile(
    r"REQUERIMENTO N[º°O.\s]{0,4}(?P<num>\d+/\d{4}),?\s*DE AUTORIA D(?:[OA]S?|OA) NOBRES? VEREADOR(?:A|ES|AS)?\s+"
    r"(?P<autor>.+?)(?:,\s*|\s+(?=SOLICITANDO\b))(?P<ementa>.+?)\.\s*[OA] PRESIDENTE:(?P<resto>.*?)"
    r"(?=\b(?:A SECRET[AÁ]RIA|O SECRET[AÁ]RIO):|ITEM DA ORDEM DO DIA|REQUERIMENTO N[º°O.\s]{0,4}\d+/\d{4}|$)"
)
# Início de qualquer requerimento (usado para limitar o trecho de cada um).
RE_PROX_REQ = re.compile(r"REQUERIMENTO N[º°O.\s]{0,4}\d+/\d{4}")
# Ordinal simples ou composto ("DÉCIMO PRIMEIRO"); a vírgula depois de "DIA" nem sempre aparece.
# Segunda forma: item sem número na ata ("O PRESIDENTE: TURNO ÚNICO DE DISCUSSÃO E VOTAÇÃO AO PROJETO...",
# ata de 16/04/2025, sessão 247). Nesse caso "ord" fica None.
RE_ITEM = re.compile(
    r"\b[OA] PRESIDENTE:\s*(?:"
    r"(?P<ord>(?:D[EÉ]CIMO\s+|VIG[EÉ]SIMO\s+)?[A-ZÀ-Ü]+(?:\s+E\s+[ÚU]NICO)?)\s+ITEM DA ORDEM DO DIA,?"
    r"|(?:PRIMEIRO |SEGUNDO )?TURNO (?:[UÚ]NICO )?DE DISCUSS[AÃ]O E VOTA[CÇ][AÃ]O"
    r")"
)
# Lista de "projetos adentrados" (protocolados): "PROTOCOLO Nº 20260856 PROJETO DE LEI Nº 1.865 AUTORIA: PREFEITO ..."
RE_ADENTRADO = re.compile(
    r"PROTOCOLO N[º°O.\s]{0,4}(?P<protocolo>\d+)\s+(?P<materia>PROJETO\s.+?N[º°O.\s]{0,4}[\d.]+(?:/\d{4})?)\s+"
    r"AUTORIA:\s*(?P<resto>.+?)(?=PROTOCOLO N[º°O.\s]{0,4}\d|INDICA[CÇ](?:[OÕ]ES|[AÃ]O):|\b[OA] PRESIDENTE:|\b(?:A SECRET[AÁ]RIA|O SECRET[AÁ]RIO):|$)"
)
# Votação nominal: só o trecho entre "ANUNCIAR SEUS VOTOS" e o próximo "O PRESIDENTE:".
# A frase de instrução termina em "...OU ME ABSTENHO." ou em "A SECRETÁRIA:"; a ata nem sempre traz a secretária.
RE_BLOCO_VOTOS = re.compile(
    r"ANUNCIAR SEUS VOTOS.*?(?:(?:A SECRET[AÁ]RIA|O SECRET[AÁ]RIO):|ABSTENHO\.)\s*"
    r"(?:(?:A SECRET[AÁ]RIA|O SECRET[AÁ]RIO):\s*)?(?P<lista>.*?)\b[OA] PRESIDENTE:"
)
# Uma entrada da lista de votação: "NOME CIVIL - PARTIDO (VOTO)". Algumas atas omitem o partido
# ("NOME CIVIL (VOTO)", ex.: 24/02/2026).
RE_VOTO = re.compile(
    r"^\s*(?P<nome>[A-ZÀ-Ü][A-ZÀ-Ü .']+?)\s*(?:\([A-Z]+\)\s*)?(?:-\s*"
    r"(?P<partido>[A-ZÀ-Ü]+)\s*)?\(+(?P<voto>APROVO|REJEITO|ME ABSTENHO|ABSTEN[CÇ][AÃ]O|AUSENTE)\)?"
)
# Entradas separadas por ";", "," ou ") E " (antes do último nome). Algumas atas omitem o ";" e
# deixam só um espaço depois do voto: "NOME - PSD (APROVO) OUTRO NOME - PL (APROVO)" (atas 253, 255, 262).
RE_SEPARA_VOTOS = re.compile(r"[;,]|(?<=\))\s+E\s+")
RE_SEPARA_VOTOS_NOMINAIS = re.compile(r"[;,]|(?<=\))\s+(?:E\s+)?(?=[A-ZÀ-Ü])")
# Erro de digitação da ata (sessão 243): a cidade entrou no meio do nome.
RE_CIDADE_NO_NOME = re.compile(r"\s-\s*Itupeva\s*-\s*SP\b", re.I)


def ler_votos(lista: str) -> list[dict]:
    votos = []
    for entrada in RE_SEPARA_VOTOS_NOMINAIS.split(lista):
        entrada = RE_CIDADE_NO_NOME.sub("", entrada)
        v = RE_VOTO.match(entrada)
        if v:
            votos.append({"nome_na_ata": v.group("nome").strip(), "partido_na_ata": v.group("partido"),
                          "voto": v.group("voto")})
    return votos
# "APROVO POR UNANIMIDADE" aparece no lugar de "APROVADO" em algumas atas (texto literal mantido).
RE_RESULTADO = re.compile(r"(APROVAD[OA]|REJEITAD[OA]|\bAPROVO POR\b)[^.]*")

# Chamada nominal para o início da Ordem do Dia: é o critério de presença do Radar.
RE_CHAMADA = re.compile(
    r"VERIFICA[CÇ][AÃ]O DE PRESEN[CÇ]A[^.]*IN[IÍ]CIO DA ORDEM DO DIA\.\s*(?:A SECRET[AÁ]RIA|O SECRET[AÁ]RIO):(?P<lista>.*?)\b[OA] PRESIDENTE:"
)
RE_ENTRADA_CHAMADA = re.compile(
    r"^\s*(?P<nome>[A-ZÀ-Ü][A-ZÀ-Ü .']+?)\s*(?:\([A-ZÀ-Ü ]+\)\s*)?-\s*"
    r"(?P<partido>[A-ZÀ-Ü]+)\s*\(+(?P<marca>PRESENTE|AUSENTE)\)?"  # ")" às vezes falta (ata de 01/09/2026); "((" às vezes aparece (sessão 253, 2025)
)


def ler_chamada(t: str) -> list[dict] | None:
    """Nomes da primeira chamada da Ordem do Dia, com PRESENTE ou AUSENTE. None se a ata não tem chamada."""
    m = RE_CHAMADA.search(t)
    if not m:
        return None
    out = []
    for entrada in RE_SEPARA_VOTOS.split(m.group("lista")):
        e = RE_ENTRADA_CHAMADA.match(entrada)
        if e:
            out.append({"nome_na_ata": e.group("nome").strip(), "partido_na_ata": e.group("partido"),
                        "marca": e.group("marca")})
    return out


def expandir_numeros(s: str) -> list[int]:
    s = s.strip()
    m = re.fullmatch(r"(\d+)\s*A\s*(\d+)", s)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        return list(range(a, b + 1)) if 0 <= b - a < 50 else []
    return [int(x) for x in re.findall(r"\d+", s)]


# Faixa de itens votados em conjunto (ata de 12/08/2025, sessão 258): "PRIMEIRO AO TERCEIRO ITEM DA ORDEM DO DIA".
RE_FAIXA = re.compile(
    r"\b[OA] PRESIDENTE:\s*(?P<ini>(?:D[EÉ]CIMO\s+|VIG[EÉ]SIMO\s+)?[A-ZÀ-Ü]+)\s+AO\s+"
    r"(?P<fim>(?:D[EÉ]CIMO\s+|VIG[EÉ]SIMO\s+)?[A-ZÀ-Ü]+)\s+(?:ITEM|ITENS) DA ORDEM DO DIA\b"
)
_ORDINAL_BASE = {"PRIMEIRO": 1, "SEGUNDO": 2, "TERCEIRO": 3, "QUARTO": 4, "QUINTO": 5, "SEXTO": 6, "SETIMO": 7,
                 "OITAVO": 8, "NONO": 9, "DECIMO": 10, "VIGESIMO": 20}
_ORDINAL_TEXTO = ["", "PRIMEIRO", "SEGUNDO", "TERCEIRO", "QUARTO", "QUINTO", "SEXTO", "SÉTIMO", "OITAVO", "NONO",
                  "DÉCIMO"]


def numero_ordinal(s: str) -> int | None:
    """'PRIMEIRO' -> 1, 'DÉCIMO PRIMEIRO' -> 11. None se não reconhecer."""
    partes = norm(s).split()
    valores = [_ORDINAL_BASE.get(p) for p in partes]
    return sum(valores) if partes and None not in valores else None


def ordinal_texto(n: int) -> str:
    """1 -> 'PRIMEIRO' (ordinal como aparece na ata). Acima de 10, o número com º."""
    return _ORDINAL_TEXTO[n] if 1 <= n < len(_ORDINAL_TEXTO) else f"{n}º"


# Fim da lista de projetos de uma faixa: a discussão ou a votação englobada, ou o encerramento.
RE_FIM_LISTA_FAIXA = re.compile(r"\b[OA] PRESIDENTE:\s*(?:EM DISCUSS|EM VOTA|ENCERRAD)")
# Cada projeto da lista começa depois de "- " (ata 258), de "PRESIDENTE: " (ata 251) ou de ". " (cabeçalho).
# Assim "DO PROJETO DE LEI Nº 1.802, SUA FALA..." (menção em fala) não abre um projeto.
RE_INICIO_PROJETO_FAIXA = re.compile(r"(?:(?<=- )|(?<=PRESIDENTE: )|(?<=\. ))(?=PROJETO\s)")


def _projetos_da_faixa(t: str, inicio_cabecalho: int, limite: int) -> tuple[list[str], int]:
    """Projetos listados depois do cabeçalho da faixa, e a posição em que a lista termina (no máximo em `limite`,
    o início da próxima marca da Ordem do Dia)."""
    prox = RE_FIM_LISTA_FAIXA.search(t, inicio_cabecalho, limite)
    fim_lista = prox.start() if prox else limite
    partes = RE_INICIO_PROJETO_FAIXA.split(t[inicio_cabecalho:fim_lista])
    # partes[0] é o cabeçalho ("... AOS SEGUINTES PROJETOS DE LEI."). Cada projeto para antes de qualquer fala.
    projetos = [re.split(r"\b[OA] PRESIDENTE:", x)[0].strip(" .-") for x in partes[1:]]
    return projetos, fim_lista


def _votacao_do_corpo(corpo: str) -> tuple[list[dict], str | None]:
    """Votos nominais e resultado de um trecho da Ordem do Dia."""
    bloco = RE_BLOCO_VOTOS.search(corpo)
    votos = ler_votos(bloco.group("lista")) if bloco else []
    m_res = list(RE_RESULTADO.finditer(corpo))
    resultado = m_res[-1].group().strip() if m_res else None
    if resultado is None:  # ex.: "PROJETO FOI RETIRADO DA ORDEM DO DIA" (texto literal da ata)
        m_ret = re.search(r"[^.:]*RETIRAD[OA][^.]*", corpo)
        resultado = m_ret.group().strip() if m_ret else None
    return votos, resultado


def analisar_ata(t: str) -> dict:
    indicacoes = []
    for g in RE_GRUPO_IND.finditer(t):
        # cada pedido do grupo abre com "INDICA:" (a ata às vezes traz "INDICAM:", mesmo com um só autor)
        itens = [x.strip(" .") for x in re.split(r"\bM?INDICAM?:", g.group("corpo")) if x.strip(" .")]
        nums = expandir_numeros(g.group("nums"))
        pareado = len(nums) == len(itens)
        for i, item in enumerate(itens):
            indicacoes.append({
                "autor_na_ata": g.group("autor").strip(),
                "numero": nums[i] if pareado else None,
                "numeros_do_grupo": nums,
                "numero_inferido_pela_ordem": pareado,
                "texto": item,
            })
    requerimentos = []
    # Votação nominal de requerimento (antes da Ordem do Dia): o trecho vai até o próximo requerimento,
    # o próximo marcador de item ou o fim do texto.
    limites = [m.start() for m in RE_PROX_REQ.finditer(t)] + [m.start() for m in RE_ITEM.finditer(t)]
    for r in RE_REQ.finditer(t):
        res = RE_RESULTADO.search(r.group("resto"))
        fim = min((x for x in limites if x > r.start()), default=len(t))
        trecho = t[r.start():fim]
        bloco = RE_BLOCO_VOTOS.search(trecho)
        votacao = ler_votos(bloco.group("lista")) if bloco else []
        # resultado da votação: o "resto" acima para na "A SECRETÁRIA:" que antecede os votos
        res_votacao = RE_RESULTADO.search(trecho, bloco.end()) if bloco else None
        requerimentos.append({
            "numero": r.group("num"),
            "autor_na_ata": r.group("autor").strip(),
            "ementa": r.group("ementa").strip(),
            "resultado": res.group().strip() if res else None,
            "votacao_nominal": votacao,
            "resultado_votacao": res_votacao.group().strip() if res_votacao else None,
        })
    itens, alertas = [], []
    # Marcas da Ordem do Dia, em ordem no texto: "X ITEM DA ORDEM DO DIA" e faixas "X AO Y ITEM DA ORDEM DO DIA".
    # A faixa também é marca mesmo quando é inválida, para o item anterior não engolir a votação dela.
    marcas = sorted(
        [{"inicio": m.start(), "fim": m.end(), "ord": m.group("ord"), "faixa": None} for m in RE_ITEM.finditer(t)]
        + [{"inicio": m.start(), "fim": m.end(), "ord": None, "faixa": m} for m in RE_FAIXA.finditer(t)],
        key=lambda x: x["inicio"])
    for k, mk in enumerate(marcas):
        fim = marcas[k + 1]["inicio"] if k + 1 < len(marcas) else len(t)
        if mk["faixa"] is None:
            corpo = t[mk["fim"]:fim]
            # o último item não pode invadir a chamada final nem o encerramento da sessão; uma nova chamada
            # "PARA CONTINUAR A ORDEM DO DIA" (vereador que chegou) fica dentro do item (ex.: 30/06/2026)
            corpo = re.split(r"VERIFICA[CÇ][AÃ]O DE PRESEN[CÇ]A(?![^.]*CONTINUAR)|DECLARO ENCERRADA", corpo, maxsplit=1)[0]
            # "PRESIDNETE" é erro de digitação da ata (sessão 258); sem ele, a fala entraria no texto da matéria
            desc = re.split(r"\b[OA] PRESID(?:ENTE|NETE):", corpo, maxsplit=1)[0].strip(" .")
            votos, resultado = _votacao_do_corpo(corpo)
            itens.append({
                "posicao": len(itens) + 1,  # a ata às vezes repete o ordinal ("SEXTO" duas vezes)
                "ordem": mk["ord"],
                "descricao": desc,
                "votacao_nominal": votos,
                "resultado": resultado,
            })
            continue
        # Faixa votada englobadamente (art. 210 do Regimento): "PRIMEIRO AO TERCEIRO ITEM ... AOS SEGUINTES PROJETOS
        # DE LEI. - PROJETO ... - PROJETO ... - PROJETO ... O PRESIDENTE: EM DISCUSSÃO ...". Cada projeto vira um item.
        ini, fim_ord = numero_ordinal(mk["faixa"].group("ini")), numero_ordinal(mk["faixa"].group("fim"))
        projetos, fim_lista = _projetos_da_faixa(t, mk["fim"], fim)
        esperado = fim_ord - ini + 1 if ini and fim_ord and fim_ord >= ini else None
        if esperado is None or len(projetos) != esperado:
            alertas.append(
                f"itens de {mk['faixa'].group('ini').lower()} a {mk['faixa'].group('fim').lower()} votados em conjunto, "
                f"{len(projetos)} projetos encontrados (a faixa tem {esperado if esperado else 'número inválido'} itens). "
                "Nenhum item foi criado; conferir a ata.")
            continue
        corpo = re.split(r"VERIFICA[CÇ][AÃ]O DE PRESEN[CÇ]A(?![^.]*CONTINUAR)|DECLARO ENCERRADA", t[fim_lista:fim], maxsplit=1)[0]
        votos, resultado = _votacao_do_corpo(corpo)  # a votação é da faixa inteira: vai só no primeiro item
        for j, projeto in enumerate(projetos):
            itens.append({
                "posicao": len(itens) + 1,
                "ordem": ordinal_texto(ini + j),
                "descricao": projeto.strip(" ."),
                "votacao_nominal": votos if j == 0 else [],
                "resultado": resultado,
                "englobada": True,
            })
    adentrados = [
        {"protocolo": m.group("protocolo"), "materia": m.group("materia").strip(), "resto": m.group("resto").strip(" .")}
        for m in RE_ADENTRADO.finditer(t)
    ]
    return {"indicacoes": indicacoes, "requerimentos": requerimentos, "ordem_do_dia": itens, "adentrados": adentrados,
            "chamada": ler_chamada(t), "alertas": alertas}


# --------------------------------------------------------------------------- Vínculo com o vereador


def casa_nome(nome_na_fonte: str, p: Parlamentar, limiar: float = 0.85) -> bool:
    n = norm(re.sub(r"^VEREADORA?\s+", "", norm(nome_na_fonte)))
    palavras = [x for x in n.split() if x not in PARTICULAS]
    if not palavras:  # nome vazio não liga a ninguém ("" está contido em qualquer apelido)
        return False
    if len(palavras) == 1:
        # Nome de uma palavra só ("PRIMO", "CHICÃO"): liga só se for igual à primeira palavra de um apelido.
        # Substring ou semelhança ligariam nomes errados (ex.: "RODRIGO" dentro de "EDUARDO RODRIGO CUSTODIO").
        return any(ap.split()[0] == palavras[0] for ap in p.apelidos() if ap)
    for ap in p.apelidos():
        if ap and (ap in n or n in ap):
            return True
        if difflib.SequenceMatcher(None, n, ap).ratio() >= limiar:
            return True
        # "EDUARDO CUSTODIO" -> "EDUARDO RODRIGO CUSTODIO": nome e sobrenome do nome civil, na mesma ordem
        resto = iter(ap.split())
        if len(palavras) >= 2 and all(x in resto for x in palavras):
            return True
    return False


PARTICULAS = {"DE", "DA", "DO", "DAS", "DOS", "E"}


def encontrar(ps: list[Parlamentar], nome: str) -> Parlamentar:
    alvo = norm(nome)
    cand = [p for p in ps if alvo in norm(p.nome) or alvo in norm(p.nome_completo)]
    if len(cand) != 1:
        nomes = ", ".join(p.nome for p in ps if p.ativo)
        raise SystemExit(f"Vereador '{nome}' não encontrado de forma única. Ativos: {nomes}")
    return cand[0]


# --------------------------------------------------------------------------- Principal


def coletar(nome: str, n_sessoes: int, usar_cache: bool) -> dict:
    c = Cliente(usar_cache)
    ps = listar_parlamentares(c)
    ativos = [p for p in ps if p.ativo]
    for p in ativos:
        completar_parlamentar(c, p)
    v = encontrar(ativos, nome)

    alertas: list[str] = []
    donos: dict[str, Parlamentar | None] = {}

    def e_do_vereador(nome_na_fonte: str) -> bool:
        """Atribui só quando o nome casa com UM vereador; ambiguidade vira alerta."""
        if nome_na_fonte not in donos:
            achados = [p for p in ativos if casa_nome(nome_na_fonte, p)]
            if len(achados) > 1:
                alertas.append(f"Nome ambíguo na fonte, não atribuído: '{nome_na_fonte}' -> "
                               + ", ".join(p.nome for p in achados))
            donos[nome_na_fonte] = achados[0] if len(achados) == 1 else None
        return donos[nome_na_fonte] is v

    sessoes: list[Sessao] = []
    for data in listar_datas_sessoes(c):
        for s in sessoes_na_data(c, data):
            detalhar_sessao(c, s)
            sessoes.append(s)
        if len(sessoes) >= n_sessoes:
            break
    sessoes = sessoes[:n_sessoes]

    resultado = {
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "aviso": (
            "Prova de conceito. Presença vem da lista estruturada do SAPL; indicações, requerimentos "
            "e votos foram extraídos automaticamente do texto das atas em PDF e podem conter erros de "
            "leitura. Confira sempre na fonte indicada em cada item."
        ),
        "vereador": {
            "cod_parlamentar": v.cod,
            "nome_parlamentar": v.nome,
            "nome_completo": v.nome_completo,
            "partido": v.partido,
            "fonte": v.url,
        },
        "sessoes": [],
        "indicacoes": [],
        "requerimentos": [],
        "votos_nominais": [],
        "calculos_do_radar": {},
        "alertas": alertas,
    }

    for s in sessoes:
        presente = any(e_do_vereador(x.split("/")[0]) for x in s.presentes)
        resultado["sessoes"].append({
            "cod_sessao_plen": s.cod, "data": s.data, "titulo": s.titulo, "tipo": s.tipo,
            "presente": presente, "total_presentes": len(s.presentes),
            "fonte": s.url, "ata": s.ata_url,
        })
        if not s.ata_url:
            alertas.append(f"Sessão {s.cod} ({s.data}) sem ata publicada.")
            continue
        t = texto_da_ata(c, s.ata_url)
        if len(t) < 500:
            alertas.append(f"Ata da sessão {s.cod} sem texto extraível (PDF escaneado?): {s.ata_url}")
            continue
        a = analisar_ata(t)
        alertas += [f"Sessão {s.cod}: {msg}" for msg in a["alertas"]]
        base = {"cod_sessao_plen": s.cod, "data_sessao": s.data, "fonte": s.ata_url}
        resultado["indicacoes"] += [{**base, **i} for i in a["indicacoes"] if e_do_vereador(i["autor_na_ata"])]
        resultado["requerimentos"] += [{**base, **r} for r in a["requerimentos"] if e_do_vereador(r["autor_na_ata"])]
        for item in a["ordem_do_dia"]:
            if not item["votacao_nominal"]:
                continue
            meus = [x for x in item["votacao_nominal"] if e_do_vereador(x["nome_na_ata"])]
            if not meus:
                alertas.append(
                    f"Sessão {s.cod}: votação nominal sem o nome do vereador "
                    f"(item {item['posicao']}, '{item['ordem']}'). Pode ser o presidente, que só vota em empate."
                )
                continue
            resultado["votos_nominais"].append({
                **base,
                "item": item["posicao"],
                "item_na_ata": item["ordem"],
                "materia": item["descricao"][:400],
                "voto": meus[0]["voto"],
                "nome_na_ata": meus[0]["nome_na_ata"],
                "resultado": item["resultado"],
            })

    # Presença só conta sessões deliberativas; audiências públicas e solenes ficam de fora do percentual.
    delib = [x for x in resultado["sessoes"] if norm(x["tipo"]) in TIPOS_DELIBERATIVOS]
    n = len(delib)
    k = sum(x["presente"] for x in delib)
    resultado["calculos_do_radar"] = {
        "sessoes_analisadas": len(resultado["sessoes"]),
        "sessoes_deliberativas": n,
        "sessoes_com_presenca": k,
        "percentual_presenca": round(100 * k / n, 1) if n else None,
        "criterio_presenca": "Nome na 'Lista de Presença na Sessão' do SAPL, só em sessões ordinárias e extraordinárias.",
        "indicacoes": len(resultado["indicacoes"]),
        "requerimentos": len(resultado["requerimentos"]),
        "votos_nominais": len(resultado["votos_nominais"]),
        "nota": "Contagens feitas pelo Radar a partir das fontes acima; não são números oficiais da Câmara.",
    }

    if not resultado["sessoes"]:
        raise ColetaInvalida("nenhuma sessão coletada")
    return resultado


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--vereador", default="Josi Moura", help="nome parlamentar ou civil (parcial)")
    ap.add_argument("--sessoes", type=int, default=6, help="quantas sessões recentes analisar")
    ap.add_argument("--saida", type=Path, help="arquivo JSON de saída")
    ap.add_argument("--sem-cache", action="store_true", help="ignora o cache local em .cache/")
    ap.add_argument("--listar", action="store_true", help="só lista os vereadores ativos")
    args = ap.parse_args()

    if args.listar:
        c = Cliente(not args.sem_cache)
        for p in listar_parlamentares(c):
            if p.ativo:
                completar_parlamentar(c, p)
                print(f"{p.cod:>4}  {p.nome:<28} {p.partido:<8} {p.nome_completo}")
        return 0

    try:
        r = coletar(args.vereador, args.sessoes, not args.sem_cache)
    except (ColetaInvalida, urllib.error.URLError) as e:
        print(f"ERRO: coleta inválida, nada foi gravado. {e}", file=sys.stderr)
        return 1

    saida = args.saida or RAIZ / "dados" / "poc" / f"{re.sub(r'[^a-z0-9]+', '-', norm(args.vereador).lower()).strip('-')}.json"
    saida.parent.mkdir(parents=True, exist_ok=True)
    tmp = saida.with_suffix(".tmp")
    tmp.write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(saida)  # gravação atômica: nunca deixa arquivo pela metade

    cal = r["calculos_do_radar"]
    print(f"{r['vereador']['nome_parlamentar']} ({r['vereador']['partido']}) - {r['vereador']['nome_completo']}")
    print(f"  presença: {cal['sessoes_com_presenca']}/{cal['sessoes_deliberativas']} sessões deliberativas "
          f"({cal['percentual_presenca']}%), de {cal['sessoes_analisadas']} sessões analisadas")
    print(f"  indicações: {cal['indicacoes']}  requerimentos: {cal['requerimentos']}  votos nominais: {cal['votos_nominais']}")
    if r["alertas"]:
        print(f"  alertas: {len(r['alertas'])} (ver JSON)")
    print(f"  gravado em {saida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
