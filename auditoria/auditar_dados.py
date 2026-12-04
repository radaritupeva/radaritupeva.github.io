"""Auditoria dos dados do Radar: compara o que o robô gravou em site/dados/radar.json
com uma amostra baixada agora, direto do portal da Câmara (SAPL e atas em PDF).

A auditoria é independente do robô: tem sua própria leitura do HTML e do PDF e não
importa as regras de leitura de scraper/. Do robô, reaproveita só o cliente HTTP
(intervalo entre requisições, User-Agent e novas tentativas), para respeitar o servidor.

Três fontes de conferência:
  1. Portal, lido agora: lista de vereadores, sessões do período e lista de presença (HTML).
  2. Atas, lidas agora: faixas de numeração das indicações, números dos requerimentos,
     chamada nominal e votos, contados no texto do PDF.
  3. Amostra manual (auditoria/amostra_manual.csv): valores que uma pessoa conferiu no
     portal. Linha sem valor fica como "pendente de confirmação".

Uso:
    python auditoria/auditar_dados.py                  # baixa de novo do portal
    python auditoria/auditar_dados.py --usar-cache     # usa o que já foi baixado (.cache/)
    python auditoria/auditar_dados.py --nova-amostra 8 # cria a planilha de conferência manual

Saída: relatório no terminal e em auditoria/relatorio.md. Termina com código 1 se
houver divergência entre o robô e o portal.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import random
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path

from pypdf import PdfReader

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scraper"))
from poc_vereador import BASE, Cliente  # noqa: E402  (só o cliente HTTP)

DADOS = RAIZ / "site" / "dados" / "radar.json"
AQUI = Path(__file__).resolve().parent
RELATORIO = AQUI / "relatorio.md"
AMOSTRA = AQUI / "amostra_manual.csv"

BATE, DIVERGE, PENDENTE = "bate", "diverge", "pendente"
NOTA_PALAVRA = "nome de uma palavra"


# ---------------------------------------------------------------- leitura própria (não usa o robô)


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip().upper()


def sem_tags(h: str) -> str:
    import html
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def html_do_portal(c: Cliente, url: str) -> str:
    raw = c.get(url)
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("iso-8859-15")


def texto_do_pdf(raw: bytes) -> str:
    t = " ".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(raw)).pages)
    t = re.sub(r"WWW\.ITUPEVA\.SP\.LEG\.BR.*?CEP\s*13295-\d{3}", " ", norm(t), flags=re.S)  # cabeçalho de página
    return re.sub(r"\s+", " ", t.replace("–", "-").replace("—", "-"))


def numeros_da_faixa(s: str) -> list[int]:
    """'433 A 435' -> [433, 434, 435]; '385, 387 E 389' -> [385, 387, 389]; '439' -> [439]."""
    s = s.strip()
    m = re.fullmatch(r"(\d+)\s*A\s*(\d+)", s)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        return list(range(a, b + 1)) if 0 <= b - a < 100 else []
    return [int(x) for x in re.findall(r"\d+", s)]


RE_FAIXA_IND = re.compile(r"INDICACA?O?E?S?\s*:\s*(?P<nums>[\d\s,AE]+?)\.\s*AUTORIA:\s*(?P<autor>.+?)\s*M?INDICAM?:")
RE_REQ = re.compile(r"REQUERIMENTO\s+N\S{0,3}\s*(?P<num>\d+/\d{4}),?\s*DE AUTORIA D(?:O|A|OS|AS|OA) NOBRES? "
                    r"(?P<vereador>VEREADOR(?:A|ES|AS)?)\s+(?P<autor>.+?)(?:,|\s+SOLICITANDO\b)")
# "A PRESIDENTE:" quando a sessão é presidida por mulher (ata 261)
RE_CHAMADA = re.compile(r"VERIFICACAO DE PRESENCA[^.]*INICIO DA ORDEM DO DIA\.\s*(?:A SECRETARIA|O SECRETARIO):(?P<lista>.*?)\b(?:O|A) PRESIDENTE:")
# "O PRESIDENTE: DÉCIMO TERCEIRO ITEM DA ORDEM DO DIA ..." (anúncio do presidente); o grupo é o ordinal
RE_ITEM_DO_PRESIDENTE = re.compile(r"\b(?:O|A) PRESIDENTE: ((?:[A-Z]+ ){1,4}?)(?:ITEM|ITENS) DA ORDEM DO DIA(\s+O PROJETO FOI RETIRADO)?")
# "O PRESIDENTE: TURNO ÚNICO DE DISCUSSÃO E VOTAÇÃO AO PROJETO DE EMENDA SUPRESSIVA Nº 01" (ata 247): item sem
# ordinal. Só conta quando o presidente anuncia direto "TURNO ÚNICO", sem ordinal antes (senão contaria em dobro).
RE_ITEM_SEM_NUMERO = re.compile(r"\b(?:O|A) PRESIDENTE: TURNO UNICO DE DISCUSSAO E VOTACAO\b")
# "O PRESIDENTE: ÚNICO ITEM DA ORDEM DO DIA, ELEIÇÃO DA MESA DIRETORA..." (posse, ata 241): não é matéria
RE_ELEICAO_MESA = re.compile(r"\s*,?\s*ELEICAO DA MESA")
# valor de cada ordinal, para contar faixas ("PRIMEIRO AO TERCEIRO ITEM" = 3 itens, ata 258)
ORDINAL_VALOR = {"PRIMEIRO": 1, "PRIMEIRA": 1, "UNICO": 1, "UNICA": 1, "SEGUNDO": 2, "SEGUNDA": 2,
                 "TERCEIRO": 3, "TERCEIRA": 3, "TECEIRO": 3, "QUARTO": 4, "QUARTA": 4, "QUINTO": 5, "QUINTA": 5,
                 "SEXTO": 6, "SEXTA": 6, "SETIMO": 7, "SETIMA": 7, "OITAVO": 8, "OITAVA": 8, "NONO": 9, "NONA": 9,
                 "DECIMO": 10, "DECIMA": 10, "VIGESIMO": 20, "VIGESIMA": 20, "TRIGESIMO": 30, "TRIGESIMA": 30}
# palavras que podem compor o ordinal (sem acento); "TECEIRO" é grafia da ata 297
ORDINAIS = {"PRIMEIRO", "PRIMEIRA", "SEGUNDO", "SEGUNDA", "TERCEIRO", "TERCEIRA", "TECEIRO", "QUARTO", "QUARTA",
            "QUINTO", "QUINTA", "SEXTO", "SEXTA", "SETIMO", "SETIMA", "OITAVO", "OITAVA", "NONO", "NONA", "DECIMO",
            "DECIMA", "VIGESIMO", "VIGESIMA", "TRIGESIMO", "TRIGESIMA", "UNICO", "UNICA", "E"}


def itens_anunciados(t: str) -> list[re.Match]:
    """Só os itens que o presidente anuncia. Menções como 'PEDIU PARA SER RETIRADO O QUARTO ITEM DA ORDEM DO DIA'
    (ata 252) não têm 'PRESIDENTE:' antes e ficam de fora."""
    return [m for m in RE_ITEM_DO_PRESIDENTE.finditer(t)
            if all(p in ORDINAIS or p == "AO" for p in m.group(1).split())]


def valor_ordinal(palavras: list[str]) -> int | None:
    """['DECIMO', 'TERCEIRO'] -> 13; ['PRIMEIRO', 'E', 'UNICO'] -> None (não é faixa que a leitura saiba somar)."""
    if not palavras or any(p not in ORDINAL_VALOR and p != "E" for p in palavras):
        return None
    valores = [ORDINAL_VALOR[p] for p in palavras if p != "E"]
    if len(valores) == 1:
        return valores[0]
    if len(valores) == 2 and valores[0] >= 10 and valores[1] < 10:
        return valores[0] + valores[1]
    return None


def quantos_itens(grupo: str) -> int:
    """'PRIMEIRO AO TERCEIRO' -> 3 (faixa anunciada de uma vez, ata 258); 'QUARTO' -> 1."""
    palavras = grupo.split()
    if "AO" in palavras:
        i = palavras.index("AO")
        a, b = valor_ordinal(palavras[:i]), valor_ordinal(palavras[i + 1:])
        if a and b and a <= b < a + 100:
            return b - a + 1
    return 1


def contar_itens(t: str) -> dict:
    """Itens da Ordem do Dia anunciados pelo presidente, sem a eleição da Mesa (posse, ata 241)."""
    total = retirados = eleicao = 0
    for m in itens_anunciados(t):
        q = quantos_itens(m.group(1))
        if RE_ELEICAO_MESA.match(t, m.end()):
            eleicao += q
            continue
        total += q
        if m.group(2):
            retirados += q
    total += len(RE_ITEM_SEM_NUMERO.findall(t))
    return {"total": total, "retirados": retirados, "eleicao_mesa": eleicao}
RE_VOTACAO = re.compile(r"ANUNCIAR SEUS VOTOS(?P<corpo>.*?)\b(?:O|A) PRESIDENTE:")
# "NOME - PARTIDO (MARCA)"; o partido falta em algumas atas
RE_ENTRADA = re.compile(r"^\s*(?P<nome>[A-Z][A-Z .']+?)\s*(?:\([A-Z ]+\)\s*)?(?:-\s*[A-Z]+\s*)?\(+(?P<marca>[A-Z ]+?)\s*(?:\)|$)")
# cabeçalho do PDF no meio do texto: "EZEQUIEL ALVES - Itupeva -SP DE OLIVEIRA - PSD (APROVO)" (ata 243)
RE_SEDE = re.compile(r"\s*-\s*ITUPEVA\s*-\s*SP\b")


def sem_sede(s: str) -> str:
    """Tira o cabeçalho do PDF que pode cair no meio de um nome, sem deixar espaço sobrando."""
    return re.sub(r"\s+", " ", RE_SEDE.sub(" ", s)).strip()
VOTOS_DADOS = {"APROVO", "REJEITO", "ME ABSTENHO", "ABSTENCAO"}


def lista_de_votos(corpo: str) -> str:
    """Texto que vem depois de 'A SECRETÁRIA:'. Sem esse nome antes da lista, a lista começa depois de
    'ME ABSTENHO.' (ata 240: '...OU ME ABSTENHO. CÉSAR ADRIANI FARALI - MDB (APROVO); ...')."""
    m = re.search(r"(?:A|O) SECRETARI[AO]:", corpo) or re.search(r"ME ABSTENHO\.", corpo)
    return corpo[m.end():] if m else corpo


def autores_da_ata(texto: str) -> list[str]:
    """'VEREADOR X E VEREADOR Y' ou 'X E DA NOBRE VEREADORA Y' -> ['X', 'Y']. Lista vazia para autoria
    coletiva sem nomes ('VEREADORES SIGNATÁRIOS')."""
    # "VEREADOR PRESIDENTE MARCAO MARCHI": o cargo não faz parte do nome
    t = sem_sede(norm(texto))
    t = re.sub(r"^(?:NOBRES?\s+)?(?:VEREADOR(?:A|ES|AS)?\s+)?(?:PRESIDENTE\s+)?", "", t)
    if re.search(r"SIGNATARI|SUBSCREVENT", t):
        return []
    return [x for x in re.split(r"\s+E\s+(?:D[AO]S?\s+)?(?:NOBRES?\s+)?(?:VEREADOR(?:A|ES|AS)?\s+)?", t) if x]


def entradas(lista: str) -> list[tuple[str, str]]:
    """'FULANO - PL (APROVO); BELTRANO - MDB (AUSENTE) E CICRANO - PSD (APROVO)' -> [(nome, marca)]."""
    out = []
    # ";" entre as entradas às vezes falta: "MARCO ANTONIO MARCHI - PSD (APROVO) CÉSAR ADRIANI FARALI - MDB (APROVO);" (atas 253, 255, 262)
    lista = sem_sede(lista)
    for pedaco in re.split(r"[;,]|(?<=\))\s+E\s+|(?<=\))\s+(?=[A-Z][A-Z .']+\s*[-(])", lista):
        m = RE_ENTRADA.match(pedaco)
        if m:
            out.append((m.group("nome").strip(), m.group("marca").strip()))
    return out


def ler_ata(t: str) -> dict:
    """Totais contados direto no texto da ata."""
    indicacoes = []  # (autor, [números])
    for m in RE_FAIXA_IND.finditer(t):
        autor = sem_sede(m.group("autor"))
        autor = re.sub(r"^VEREADOR(?:A|ES|AS)?\s+", "", autor)
        indicacoes.append((autor, numeros_da_faixa(m.group("nums"))))
    reqs = {}
    for m in RE_REQ.finditer(t):
        # None quando a autoria é coletiva sem nomes ("VEREADORES SIGNATÁRIOS")
        reqs.setdefault(m.group("num"), m.group("autor").strip() if autores_da_ata(m.group("autor")) else None)
    chamada = RE_CHAMADA.search(t)
    votos = []  # (nome civil, voto) em todas as votações nominais
    for bloco in RE_VOTACAO.finditer(t):
        votos += [(n, v) for n, v in entradas(lista_de_votos(bloco.group("corpo"))) if v in VOTOS_DADOS | {"AUSENTE"}]
    itens = contar_itens(t)
    return {
        "indicacoes": indicacoes,
        "requerimentos": reqs,
        "chamada": entradas(chamada.group("lista")) if chamada else None,
        "votacoes_nominais": len(re.findall(r"ANUNCIAR SEUS VOTOS", t)),
        "votos_dados_no_texto": len(re.findall(r"\(+(?:APROVO|REJEITO|ME ABSTENHO|ABSTENCAO)\)", t)),
        "votos": votos,
        # só o que o presidente anuncia ("O PRESIDENTE: QUARTO ITEM DA ORDEM DO DIA"); menções como
        # "PEDIU PARA SER RETIRADO O QUARTO ITEM DA ORDEM DO DIA" (ata 252) não contam
        "itens_ordem_do_dia": itens["total"],
        # "SÉTIMO ITEM DA ORDEM DO DIA O PROJETO FOI RETIRADO DA PAUTA": a ata não diz qual projeto
        "itens_retirados_sem_nome": itens["retirados"],
        # eleição da Mesa na posse (ata 241): fica fora da contagem, não é matéria
        "itens_eleicao_mesa": itens["eleicao_mesa"],
    }


# ---------------------------------------------------------------- nomes: exato ou aproximado


class Nomes:
    """Liga um nome da fonte a um vereador. Exato (nome parlamentar ou civil, sem acento) ou
    aproximado (semelhança >= 0,85 e sem empate); o aproximado vai para a lista de pendências."""

    def __init__(self, vereadores: list[dict]):
        self.chaves = [(norm(v["nome"]), v["cod"]) for v in vereadores] + \
                      [(norm(v["nome_completo"]), v["cod"]) for v in vereadores]
        self.parlamentares = [(norm(v["nome"]), v["cod"]) for v in vereadores]
        self.aproximados: dict[str, tuple[int, str]] = {}
        self.sem_vinculo: Counter = Counter()

    def palavra_solta(self, nome: str) -> bool:
        """Nome de uma palavra só ('PRIMO', 'CHICAO') que é a primeira palavra do nome parlamentar de um ÚNICO
        vereador e não é nome exato. Liga por aproximação: vai para as pendências."""
        n = norm(nome)
        if not n or " " in n or any(chave == n for chave, _ in self.chaves):
            return False
        return len({cod for chave, cod in self.parlamentares if chave.split()[0] == n}) == 1

    def cod(self, nome: str) -> int | None:
        n = norm(nome)
        # "EVERALDO (PRIMO DO HORTENSIA)": vale o nome inteiro, o de dentro ou o de fora dos parênteses
        partes = [n] + [norm(x) for x in re.findall(r"\(([^)]+)\)", n)] + [norm(re.sub(r"\(.*?\)", " ", n))]
        for parte in partes:
            for chave, cod in self.chaves:
                if chave == parte:
                    return cod
        # "PRIMO", "CHICAO": nome de uma palavra só, ligado ao vereador de mesmo primeiro nome parlamentar
        if self.palavra_solta(n):
            cod = next(c for chave, c in self.parlamentares if chave.split()[0] == n)
            self.aproximados[n] = (cod, NOTA_PALAVRA)
            return cod
        # "EZEQUIEL ALVES": início de um só nome civil -> aproximado, vai para as pendências
        inicio = {cod for chave, cod in self.chaves if len(n.split()) >= 2 and chave.startswith(n + " ")}
        if len(inicio) == 1:
            cod = inicio.pop()
            self.aproximados[n] = (cod, "início do nome civil")
            return cod
        # "EDUARDO CUSTODIO", "VINCENZO JUBA": todas as palavras saem do nome civil ou do parlamentar
        # de um só vereador -> aproximado, vai para as pendências
        palavras = set(n.split()) - {"DE", "DA", "DO", "DAS", "DOS"}
        mistura = {cod for cod in {c for _, c in self.chaves} if len(palavras) >= 2 and palavras <= set(
            " ".join(chave for chave, c in self.chaves if c == cod).split())}
        if len(mistura) == 1:
            cod = mistura.pop()
            self.aproximados[n] = (cod, "palavras do nome civil e do parlamentar")
            return cod
        notas = sorted(((SequenceMatcher(None, n, chave).ratio(), cod) for chave, cod in self.chaves), reverse=True)
        melhor, segundo = notas[0], next((x for x in notas[1:] if x[1] != notas[0][1]), (0, None))
        if melhor[0] >= 0.85 and melhor[0] - segundo[0] >= 0.05:
            self.aproximados[n] = (melhor[1], f"semelhança {melhor[0]:.2f}".replace(".", ","))
            return melhor[1]
        self.sem_vinculo[n] += 1
        return None


# ---------------------------------------------------------------- auditoria


class Relatorio:
    def __init__(self):
        self.itens: list[dict] = []

    def add(self, area, item, robo, portal, status=None, detalhe="", fonte=""):
        if status is None:
            status = BATE if robo == portal else DIVERGE
        self.itens.append({"area": area, "item": item, "robo": robo, "portal": portal,
                           "status": status, "detalhe": detalhe, "fonte": fonte})

    def de(self, status):
        return [i for i in self.itens if i["status"] == status]


def conferir_com_palavras(robo: int, total: int, sw: int, nome: str) -> tuple[str, str]:
    """Contagem por vereador. 'total' é o portal com os nomes de uma palavra ligados (sw casos). Se a diferença
    com o robô for exatamente esses casos, a linha vai para pendentes, não para divergência."""
    if not sw:
        return (BATE if robo == total else DIVERGE), ""
    obs = (f"Inclui {sw} caso(s) de nome de uma palavra na ata, ligado(s) a {nome} por aproximação; conferir.")
    if robo in (total, total - sw):
        return PENDENTE, obs
    return DIVERGE, ""


def auditar(usar_cache: bool) -> tuple[Relatorio, dict]:
    D = json.loads(DADOS.read_text(encoding="utf-8"))
    c = Cliente(usar_cache=usar_cache)
    R = Relatorio()
    nomes = Nomes(D["vereadores"])
    ver = {v["cod"]: v for v in D["vereadores"]}

    # 1. Vereadores ativos
    url = f"{BASE}/consultas/parlamentar/parlamentar_index_html"
    linhas = re.findall(r'cod_parlamentar=(\d+)"><b>(.*?)</b></a></td>\s*<td[^>]*>(.*?)</td>\s*<td[^>]*>(.*?)</td>',
                        html_do_portal(c, url), re.S)
    ativos = {int(cod): (sem_tags(n), sem_tags(p)) for cod, n, p, a in linhas if sem_tags(a).upper() == "SIM"}
    robo = {v["cod"]: (v["nome"], v["partido"]) for v in D["vereadores"]}
    R.add("Vereadores", "Vereadores em exercício (quantidade)", len(robo), len(ativos), fonte=url)
    for cod in sorted(set(robo) | set(ativos), key=lambda k: norm((robo.get(k) or ativos.get(k))[0])):
        a, b = robo.get(cod), ativos.get(cod)
        if a != b:
            R.add("Vereadores", f"Nome e partido (código {cod})", " / ".join(a) if a else "ausente",
                  " / ".join(b) if b else "ausente", DIVERGE, fonte=url)
    if all(robo.get(k) == ativos.get(k) for k in set(robo) | set(ativos)):
        R.add("Vereadores", "Nome parlamentar e partido de cada vereador", "13 conferidos", "iguais", BATE, fonte=url)

    # 2. Sessões do período
    url = f"{BASE}/consultas/sessao_plenaria/sessao_plenaria_index_html"
    sel = re.search(r'<select id="lst_dat_sessao".*?</select>', html_do_portal(c, url), re.S)
    datas_portal = re.findall(r'value="(\d{2}/\d{2}/\d{4})"', sel.group()) if sel else []
    para_data = lambda d: datetime.strptime(d, "%d/%m/%Y")
    ini, fim = para_data(D["periodo"]["inicio"]), para_data(D["periodo"]["fim"])
    no_periodo = sorted({d for d in datas_portal if ini <= para_data(d) <= fim}, key=para_data)
    datas_robo = sorted({s["data"] for s in D["sessoes"]}, key=para_data)
    R.add("Sessões", f"Datas com sessão entre {D['periodo']['inicio']} e {D['periodo']['fim']}",
          ", ".join(datas_robo), ", ".join(no_periodo), fonte=url)

    # 3. Cada sessão: presença (HTML) e totais da ata (PDF)
    presenca_portal: dict[int, set[int]] = {}
    presenca_sw: dict[int, set[int]] = {}  # sessão -> vereadores ligados por nome de uma palavra
    por_vereador = {k: defaultdict(int) for k in ("ind", "req", "votos")}
    sw_vereador = {k: defaultdict(int) for k in ("ind", "req", "votos")}  # quanto de cada conta veio de nome de uma palavra

    def cods_de(lista: list[str]) -> dict[int, bool]:
        """cod -> se algum nome que levou a ele é de uma palavra só."""
        out: dict[int, bool] = {}
        for x in lista:
            cod = nomes.cod(x)
            if cod is not None:
                out[cod] = out.get(cod, False) or nomes.palavra_solta(x)
        return out

    def sw_de(lista: list[str]) -> set[int]:
        return {nomes.cod(x) for x in lista if nomes.palavra_solta(x)} - {None}

    explicado: dict[int, int] = defaultdict(int)  # diferença de indicações já avisada pelo robô, por vereador
    req_vistos: set[str] = set()
    for s in sorted(D["sessoes"], key=lambda s: para_data(s["data"])):
        rot = f"{s['data']} ({s['tipo']})"
        # Presença. Critério do projeto: chamada nominal do início da Ordem do Dia, na ata.
        # Sem chamada (ou fora das sessões deliberativas), vale a lista de presença da página da sessão no SAPL.
        h = html_do_portal(c, s["fonte"])
        bloco = re.search(r"Lista de Presen(?:&ccedil;|ç)a na Sess(?:&atilde;|ã)o</legend>(.*?)</fieldset>", h, re.S)
        cods_sapl, nomes_sapl = None, []
        if bloco:
            nomes_sapl = [sem_tags(x).split("/")[0]
                          for x in re.findall(r'<td class="texto"[^>]*>(.*?)</td>', bloco.group(1), re.S)]
            cods_sapl = {nomes.cod(n) for n in nomes_sapl} - {None}
        a = ler_ata(texto_do_pdf(c.get(s["ata"]))) if s.get("ata") else None
        if not s.get("ata"):
            R.add("Atas", f"{rot}: ata", "sem ata", "sem ata", PENDENTE, "Sessão sem ata publicada.", s["fonte"])
        cods_ata = ({nomes.cod(n) for n, m in a["chamada"] if m == "PRESENTE"} - {None}
                    if a and a["chamada"] else None)

        if s["deliberativa"] and cods_ata is not None:
            esperado, criterio, fonte_esperada, url = cods_ata, "chamada da Ordem do Dia na ata", "ata", s["ata"]
            sw = sw_de([n for n, m in a["chamada"] if m == "PRESENTE"])
        elif cods_sapl is not None:
            esperado, criterio, fonte_esperada, url = cods_sapl, "lista de presença do SAPL", "sapl", s["fonte"]
            sw = sw_de(nomes_sapl)
            if s["deliberativa"]:
                R.add("Presença", f"{rot}: chamada nominal na ata", "-", "não encontrada", PENDENTE,
                      "A ata não tem a chamada no formato esperado; vale a lista do SAPL. Conferir à mão.", s["ata"])
        else:
            R.add("Presença", f"{rot}: presença", len(s["presentes"]), "nenhuma fonte lida", PENDENTE,
                  "Nem a ata nem a página da sessão trouxeram a presença no formato esperado. Conferir à mão.", s["fonte"])
            continue
        presenca_portal[s["cod"]] = esperado
        presenca_sw[s["cod"]] = sw
        faltam = [ver[x]["nome"] for x in set(s["presentes"]) - esperado]
        sobram = [ver[x]["nome"] for x in esperado - set(s["presentes"])]
        fonte_ok = s.get("presenca_fonte", "sapl") == fonte_esperada
        # diferença só nos nomes de uma palavra ligados por aproximação -> pendente; outra diferença -> divergência
        diferenca = set(s["presentes"]) ^ esperado
        if not fonte_ok or diferenca - sw:
            status_pres = DIVERGE
        else:
            status_pres = PENDENTE if sw else BATE
        obs_sw = ("Nome de uma palavra na lista ligado por aproximação a "
                  + ", ".join(ver[x]["nome"] for x in sw) + "; conferir.") if sw else ""
        R.add("Presença", f"{rot}: presentes ({criterio})", len(s["presentes"]), len(esperado), status_pres,
              "; ".join(x for x in [f"só no robô: {', '.join(faltam)}" if faltam else "",
                                    f"só no portal: {', '.join(sobram)}" if sobram else "",
                                    "" if fonte_ok else f"o robô usou a fonte '{s.get('presenca_fonte')}'",
                                    obs_sw] if x), url)
        if s["deliberativa"] and cods_ata is not None and cods_sapl is not None:
            difere = cods_ata ^ cods_sapl
            R.add("Presença", f"{rot}: lista do SAPL (segunda fonte)", len(cods_ata), len(cods_sapl), BATE,
                  "" if not difere else "A lista do SAPL difere da chamada para: "
                  + ", ".join(ver[x]["nome"] for x in difere) + ". Vale a chamada da ata (critério do projeto).",
                  s["fonte"])
        if a is None or not s["deliberativa"]:
            continue

        # matérias da sessão segundo o robô
        da_sessao = [m for m in D["materias"] if any(o["sessao"] == s["cod"] for o in m["ocorrencias"])]
        n_ind_robo = sum(1 for m in da_sessao if m["tipo"] == "INDICACAO")
        n_ind_ata = sum(len(nums) for _, nums in a["indicacoes"])
        avisado_na_sessao = 0  # diferença dos grupos que o robô já marcou (faixa_diverge)
        for autor, nums in a["indicacoes"]:  # grupo a grupo: faixa anunciada x textos lidos pelo robô
            grupo = [m for m in da_sessao if m["tipo"] == "INDICACAO" and m.get("numeros_do_grupo") == nums]
            if len(grupo) != len(nums):
                faixa = f"{nums[0]} a {nums[-1]}" if len(nums) > 1 else str(nums[0])
                # O robô marca esses grupos (faixa_diverge) e avisa no site: a diferença está explicada,
                # mas só a leitura do PDF diz qual número vale. Sem a marca, é divergência de verdade.
                avisado = bool(grupo) and all(m.get("faixa_diverge") for m in grupo)
                for cod in {nomes.cod(x) for x in autores_da_ata(autor)} - {None}:
                    if avisado:
                        explicado[cod] += len(grupo) - len(nums)
                if avisado:
                    avisado_na_sessao += len(grupo) - len(nums)
                R.add("Matérias", f"{rot}: indicações {faixa}, autoria {autor.title()}", f"{len(grupo)} textos",
                      f"{len(nums)} números", PENDENTE if avisado else DIVERGE,
                      "A faixa anunciada na ata não bate com a quantidade de pedidos (\"INDICA:\") escritos no grupo. "
                      "Pode ser erro de digitação na ata ou dois pedidos colados no texto. Conferir no PDF."
                      + (" O robô também detectou e avisa na página." if avisado else ""), s["ata"])
        so_avisado = n_ind_robo != n_ind_ata and n_ind_robo - n_ind_ata == avisado_na_sessao
        R.add("Matérias", f"{rot}: indicações (numeração oficial lida na ata)", n_ind_robo, n_ind_ata,
              PENDENTE if so_avisado else None,
              "O robô conta os textos lidos; a ata dá as faixas de números (ex.: 433 a 435)."
              + (" A diferença vem só dos grupos em que a faixa não bate com os pedidos, listados abaixo."
                 if so_avisado else ""), fonte=s["ata"])
        n_req_robo = sum(1 for m in da_sessao if m["tipo"] == "REQUERIMENTO")
        R.add("Matérias", f"{rot}: requerimentos (números distintos na ata)", n_req_robo, len(a["requerimentos"]),
              fonte=s["ata"])
        vts = [v for v in D["votacoes"] if v["sessao"] == s["cod"]]
        R.add("Votações", f"{rot}: votações nominais", len(vts), a["votacoes_nominais"], fonte=s["ata"])
        dados_robo = sum(1 for v in vts for x in v["votos"] if x["voto"] != "AUSENTE")
        R.add("Votações", f"{rot}: votos dados (aprovo, rejeito, abstenção)", dados_robo, a["votos_dados_no_texto"],
              fonte=s["ata"])
        itens_robo = len({o["item"] for m in da_sessao for o in m["ocorrencias"]
                          if o["sessao"] == s["cod"] and o["etapa"] == "Ordem do Dia"})
        retirados = a["itens_retirados_sem_nome"]
        so_retirados = retirados and itens_robo == a["itens_ordem_do_dia"] - retirados
        eleicao = a["itens_eleicao_mesa"]
        R.add("Matérias", f"{rot}: itens da Ordem do Dia", itens_robo, a["itens_ordem_do_dia"],
              PENDENTE if so_retirados else None,
              "Contagem da expressão \"item da Ordem do Dia\" no texto da ata."
              + (f" A diferença são {retirados} item(ns) retirado(s) da pauta sem o nome do projeto na ata; "
                 "o robô avisa e não cria matéria." if so_retirados else "")
              + (" Fora da contagem: eleição da Mesa Diretora, não é matéria." if eleicao else ""), fonte=s["ata"])

        # por vereador
        # Autoria conjunta ("X E Y") conta para cada autor reconhecido.
        for autor, nums in a["indicacoes"]:
            for cod, sw in cods_de(autores_da_ata(autor)).items():
                por_vereador["ind"][cod] += len(nums)
                if sw:
                    sw_vereador["ind"][cod] += len(nums)
        for num, autor in a["requerimentos"].items():
            if autor and num not in req_vistos:
                for cod, sw in cods_de(autores_da_ata(autor)).items():
                    por_vereador["req"][cod] += 1
                    if sw:
                        sw_vereador["req"][cod] += 1
            req_vistos.add(num)
        for nome, voto in a["votos"]:
            cod = nomes.cod(nome)
            if cod is not None and voto != "AUSENTE":
                por_vereador["votos"][cod] += 1
                if nomes.palavra_solta(nome):
                    sw_vereador["votos"][cod] += 1

    # 4. Totais por vereador
    delib = [s for s in D["sessoes"] if s["deliberativa"]]
    for v in sorted(D["vereadores"], key=lambda v: norm(v["nome"])):
        k = v["cod"]
        robo_pres = sum(1 for s in delib if k in s["presentes"])
        portal_pres = sum(1 for s in delib if k in presenca_portal.get(s["cod"], set()))
        sw_pres = sum(1 for s in delib if k in presenca_sw.get(s["cod"], set()))
        st, obs = conferir_com_palavras(robo_pres, portal_pres, sw_pres, v["nome"])
        R.add("Por vereador", f"{v['nome']}: presença (sessões deliberativas)",
              f"{robo_pres} de {len(delib)}", f"{portal_pres} de {len(delib)}", st, obs, fonte=v["fonte"])
        ms = [m for m in D["materias"] if k in [m["vereador"], *m.get("coautores", [])]]  # coautoria conta para cada um
        ind_robo, ind_portal = sum(1 for m in ms if m["tipo"] == "INDICACAO"), por_vereador["ind"][k]
        so_avisado = ind_robo != ind_portal and ind_robo - ind_portal == explicado[k]
        st, obs = conferir_com_palavras(ind_robo, ind_portal, sw_vereador["ind"][k], v["nome"])
        R.add("Por vereador", f"{v['nome']}: indicações", ind_robo, ind_portal,
              PENDENTE if so_avisado else st,
              "Robô: textos lidos. Portal: soma das faixas anunciadas na ata. "
              + ("A diferença vem só dos grupos em que a faixa não bate com os pedidos, listados nesta seção."
                 if so_avisado else "") + (" " + obs if obs else ""), fonte=v["fonte"])
        req_robo, req_portal = sum(1 for m in ms if m["tipo"] == "REQUERIMENTO"), por_vereador["req"][k]
        st, obs = conferir_com_palavras(req_robo, req_portal, sw_vereador["req"][k], v["nome"])
        R.add("Por vereador", f"{v['nome']}: requerimentos", req_robo, req_portal, st, obs, fonte=v["fonte"])
        votos_robo = sum(1 for vt in D["votacoes"] for x in vt["votos"] if x["vereador"] == k and x["voto"] != "AUSENTE")
        st, obs = conferir_com_palavras(votos_robo, por_vereador["votos"][k], sw_vereador["votos"][k], v["nome"])
        R.add("Por vereador", f"{v['nome']}: votos nominais dados", votos_robo, por_vereador["votos"][k], st, obs,
              fonte=v["fonte"])

    # 5. Pendências que a auditoria automática não resolve
    for n, (cod, nota) in sorted(nomes.aproximados.items()):
        if nota == NOTA_PALAVRA:
            R.add("Nomes", f"\"{n.title()}\" (nome de uma palavra) ligado a {ver[cod]['nome']}", ver[cod]["nome"],
                  "nome de uma palavra na ata", PENDENTE,
                  f"Nome de uma palavra na ata ('{n}') ligado a {ver[cod]['nome']}; conferir.")
            continue
        R.add("Nomes", f"\"{n.title()}\" ligado a {ver[cod]['nome']} ({nota})", ver[cod]["nome"],
              "nome escrito de outro jeito na fonte", PENDENTE, "Confirmar que é a mesma pessoa.")
    for n, q in sorted(nomes.sem_vinculo.items()):
        R.add("Nomes", f"\"{n.title()}\" sem vínculo com vereador ({q}x)", "-", n.title(), PENDENTE,
              "A auditoria não ligou este nome a nenhum vereador. Conferir se é vereador, outra pessoa ou erro de leitura.")
    nao_atrib = [m for m in D["materias"] if m["vereador"] is None and m["tipo_de_autor"] in ("coletiva", "nao_informado")]
    if nao_atrib:
        R.add("Matérias", "Matérias sem autor individual na ata (signatários ou autoria não informada)",
              len(nao_atrib), "não atribuíveis", PENDENTE,
              "A ata não lista os nomes. Só o processo da matéria na Câmara confirmaria a autoria.")
    projetos = [m for m in D["materias"] if m["tipo"] not in ("INDICACAO", "REQUERIMENTO")]
    R.add("Matérias", "Projetos, moções e emendas", len(projetos), "sem cadastro oficial estruturado", PENDENTE,
          "O cadastro de matérias do SAPL parou em 2021 e a pesquisa de matérias responde HTTP 503. "
          "Só a leitura das atas confirma esses itens; não há segunda fonte oficial.", f"{BASE}/generico/materia_pesquisar_proc")
    inferidos = [m for m in D["materias"] if m.get("numero_inferido")]
    if inferidos:
        R.add("Matérias", "Indicações com número atribuído pela ordem de leitura", len(inferidos), "faixa da ata",
              PENDENTE, "A ata dá a faixa (ex.: 483 a 485), não o número de cada texto. A ordem é suposição do robô.")

    # 6. Amostra manual
    conferir_amostra(R, D)
    return R, D


# ---------------------------------------------------------------- amostra manual

CAMPOS_AMOSTRA = ["sessao", "vereador", "campo", "valor_no_portal", "onde_conferir", "conferido_por", "conferido_em"]
CAMPOS_VALIDOS = {"presenca": "presente na sessão? (sim/não)", "indicacoes": "nº de indicações na sessão",
                  "requerimentos": "nº de requerimentos na sessão", "votos": "nº de votos nominais dados na sessão"}


def valor_do_robo(D: dict, data: str, nome: str, campo: str):
    v = next((x for x in D["vereadores"] if norm(x["nome"]) == norm(nome)), None)
    s = next((x for x in D["sessoes"] if x["data"] == data), None)
    if not v or not s:
        return None
    if campo == "presenca":
        return "sim" if v["cod"] in s["presentes"] else "não"
    if campo == "votos":
        return sum(1 for vt in D["votacoes"] if vt["sessao"] == s["cod"] for x in vt["votos"]
                   if x["vereador"] == v["cod"] and x["voto"] != "AUSENTE")
    tipo = {"indicacoes": "INDICACAO", "requerimentos": "REQUERIMENTO"}[campo]
    return sum(1 for m in D["materias"] if v["cod"] in [m["vereador"], *m.get("coautores", [])] and m["tipo"] == tipo
               and any(o["sessao"] == s["cod"] for o in m["ocorrencias"]))


def conferir_amostra(R: Relatorio, D: dict) -> None:
    if not AMOSTRA.exists():
        R.add("Amostra manual", "Planilha de conferência manual", "-", "não criada", PENDENTE,
              "Crie com --nova-amostra N e preencha a coluna valor_no_portal olhando o portal.")
        return
    with AMOSTRA.open(encoding="utf-8-sig", newline="") as f:
        for linha in csv.DictReader(f):
            item = f"{linha['vereador']}, {linha['sessao']}: {CAMPOS_VALIDOS.get(linha['campo'], linha['campo'])}"
            robo = valor_do_robo(D, linha["sessao"], linha["vereador"], linha["campo"])
            portal = (linha.get("valor_no_portal") or "").strip()
            if robo is None:
                R.add("Amostra manual", item, "-", portal or "-", PENDENTE, "Sessão ou vereador fora dos dados atuais.")
            elif not portal:
                R.add("Amostra manual", item, robo, "-", PENDENTE, "Ainda não conferido por uma pessoa.",
                      linha.get("onde_conferir", ""))
            else:
                ok = norm(str(robo)) == norm(portal)
                quem = " ".join(x for x in [linha.get("conferido_por"), linha.get("conferido_em")] if x)
                R.add("Amostra manual", item, robo, portal, BATE if ok else DIVERGE,
                      f"Conferido por {quem}." if quem else "", linha.get("onde_conferir", ""))


def nova_amostra(n: int) -> None:
    D = json.loads(DADOS.read_text(encoding="utf-8"))
    sorteio = random.Random(D["gerado_em"])  # mesma amostra para os mesmos dados
    delib = [s for s in D["sessoes"] if s["deliberativa"]]
    linhas = []
    for _ in range(n):
        s, v = sorteio.choice(delib), sorteio.choice(D["vereadores"])
        campo = sorteio.choice(list(CAMPOS_VALIDOS))
        onde = s["fonte"] if campo == "presenca" else s["ata"]
        linhas.append({"sessao": s["data"], "vereador": v["nome"], "campo": campo, "valor_no_portal": "",
                       "onde_conferir": onde, "conferido_por": "", "conferido_em": ""})
    if AMOSTRA.exists():
        sys.exit(f"{AMOSTRA} já existe; apague ou renomeie antes de sortear outra amostra.")
    with AMOSTRA.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS_AMOSTRA)
        w.writeheader()
        w.writerows(linhas)
    print(f"{len(linhas)} linhas sorteadas em {AMOSTRA}. Abra cada link, confira e preencha "
          f"valor_no_portal, conferido_por e conferido_em.")


# ---------------------------------------------------------------- relatório


def escrever(R: Relatorio, D: dict, usar_cache: bool) -> str:
    def tabela(itens, com_detalhe):
        cab = "| Área | Item | Robô | Portal | " + ("Observação | " if com_detalhe else "") + "Fonte |"
        sep = "|---|---|---|---|" + ("---|" if com_detalhe else "") + "---|"
        linhas = [cab, sep]
        for i in itens:
            fonte = f"[abrir]({i['fonte']})" if i["fonte"] else ""
            cel = [i["area"], i["item"], str(i["robo"]), str(i["portal"])] + ([i["detalhe"]] if com_detalhe else []) + [fonte]
            linhas.append("| " + " | ".join(x.replace("|", "/") for x in cel) + " |")
        return "\n".join(linhas)

    bate, diverge, pend = R.de(BATE), R.de(DIVERGE), R.de(PENDENTE)
    agora = datetime.now().strftime("%d/%m/%Y %H:%M")
    partes = [
        "# Auditoria dos dados do Radar Itupeva",
        "",
        f"Gerado em {agora}. Dados do robô: `site/dados/radar.json`, coletados em {D['gerado_em'][:10]}, "
        f"{len(D['sessoes'])} sessões de {D['periodo']['inicio']} a {D['periodo']['fim']}. "
        + ("Portal lido do cache local (`.cache/`)." if usar_cache else "Portal lido agora, direto do SAPL da Câmara."),
        "",
        "## Resumo",
        "",
        "| Situação | Conferências |",
        "|---|---|",
        f"| Os números batem | {len(bate)} |",
        f"| Divergências identificadas | {len(diverge)} |",
        f"| Pendentes de confirmação | {len(pend)} |",
        "",
        "## Divergências identificadas",
        "",
        tabela(diverge, True) if diverge else "Nenhuma divergência entre o robô e o portal.",
        "",
        "## Pendentes de confirmação",
        "",
        "Itens que a auditoria automática não consegue confirmar sozinha.",
        "",
        tabela(pend, True) if pend else "Nenhuma pendência.",
        "",
        "## Onde os números batem",
        "",
        tabela(bate, True),
        "",
        "## Como a auditoria funciona",
        "",
        "- O script `auditoria/auditar_dados.py` tem leitura própria do HTML e do PDF. Não usa as regras de leitura do robô; do robô, usa só o cliente HTTP, que respeita o intervalo entre requisições.",
        "- **Presença:** a chamada nominal do início da Ordem do Dia, lida na ata (critério do projeto). Sem chamada, a lista de presença da página da sessão no SAPL. A lista do SAPL também é lida como segunda fonte, e as diferenças aparecem na observação.",
        "- **Indicações:** cada grupo da ata é conferido sozinho (faixa anunciada x pedidos escritos), além da soma das faixas de numeração que a ata anuncia (\"INDICAÇÕES: 433 A 435\"). O robô conta os textos de cada pedido.",
        "- **Requerimentos:** números distintos de \"REQUERIMENTO Nº ..., DE AUTORIA ...\" na ata.",
        "- **Votos:** quantidade de \"(APROVO)\", \"(REJEITO)\" e \"(ME ABSTENHO)\" no texto da ata.",
        "- **Itens da Ordem do Dia:** cada item que o presidente anuncia (\"QUARTO ITEM DA ORDEM DO DIA\"); faixa anunciada de uma vez (\"PRIMEIRO AO TERCEIRO ITEM\") conta cada item; item sem número (\"TURNO ÚNICO DE DISCUSSÃO E VOTAÇÃO AO PROJETO...\") conta 1. A eleição da Mesa Diretora na posse não entra, por não ser matéria.",
        "- **Nome de uma palavra só** (\"PRIMO\", \"CHICÃO\"): ligado ao vereador cujo nome parlamentar começa com a mesma palavra, só quando há um único. É aproximação: vai para pendentes de confirmação.",
        "- **Amostra manual:** `auditoria/amostra_manual.csv`, preenchida por uma pessoa que conferiu o portal.",
        "- Limite: a auditoria e o robô usam a mesma biblioteca para extrair o texto do PDF (`pypdf`). Um erro de extração que afete os dois só aparece na amostra manual.",
    ]
    return "\n".join(partes) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="Audita os dados do Radar contra o portal da Câmara.")
    ap.add_argument("--usar-cache", action="store_true", help="não baixa de novo; usa .cache/")
    ap.add_argument("--nova-amostra", type=int, metavar="N", help="sorteia N conferências manuais e sai")
    args = ap.parse_args()
    if args.nova_amostra:
        nova_amostra(args.nova_amostra)
        return 0

    R, D = auditar(args.usar_cache)
    RELATORIO.write_text(escrever(R, D, args.usar_cache), encoding="utf-8")

    bate, diverge, pend = R.de(BATE), R.de(DIVERGE), R.de(PENDENTE)
    print(f"\nAUDITORIA: {len(bate)} batem, {len(diverge)} divergências, {len(pend)} pendentes de confirmação\n")
    for titulo, itens in (("DIVERGÊNCIAS", diverge), ("PENDENTES DE CONFIRMAÇÃO", pend)):
        print(f"== {titulo} ({len(itens)})")
        for i in itens:
            print(f"  [{i['area']}] {i['item']}: robô {i['robo']} | portal {i['portal']}"
                  + (f"\n      {i['detalhe']}" if i["detalhe"] else ""))
        print()
    print(f"== BATEM ({len(bate)}): " + "; ".join(sorted({i['area'] for i in bate})))
    print(f"\nRelatório completo: {RELATORIO}")
    return 1 if diverge else 0


if __name__ == "__main__":
    sys.exit(main())
