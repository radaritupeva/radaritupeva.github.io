"""Locais (bairros e vias) e temas citados nas matérias, e o cruzamento de pedidos repetidos.

Tudo aqui é cálculo do Radar sobre o texto das atas: a Câmara não publica o bairro
nem o tema de cada pedido. As regras são as mesmas para todas as matérias e estão
documentadas no README.md (seção "Busca por bairro e pedidos repetidos").

Escolhas importantes:
  * Grafias diferentes NÃO são unidas automaticamente ("MONTE SERRAT" e "NOVA MONTE
    SERRAT" são locais distintos). Juntar por aproximação criaria repetições falsas.
    Uniões conferidas à mão entram em APELIDOS.
  * "Mesmo pedido" = mesmo local + pelo menos um tema em comum + sessões em datas diferentes.
"""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict

# ---------------------------------------------------------------- normalização


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip().upper()


def _alinhado(original: str) -> tuple[str, str]:
    """Versão sem acentos com o MESMO comprimento do original, para recortar o nome com acentos."""
    orig = re.sub(r"\s+", " ", original or "").strip()
    sem = "".join(normalizar(c) or c for c in orig)
    return (orig, sem) if len(sem) == len(orig) else (sem, sem)


def slug(texto: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", normalizar(texto).lower()).strip("-")


MINUSCULAS = {"DE", "DA", "DO", "DAS", "DOS", "E", "Y"}
ROMANOS = re.compile(r"^(I|II|III|IV|V|VI|VII|VIII|IX|X)$")


def nome_bonito(texto: str) -> str:
    """'PARQUE DAS HORTÊNSIAS' -> 'Parque das Hortênsias' (só para exibir o nome do local)."""
    partes = []
    for i, p in enumerate(texto.split()):
        if ROMANOS.match(p):
            partes.append(p)
        elif i > 0 and normalizar(p) in MINUSCULAS:
            partes.append(p.lower())
        else:
            partes.append(p[:1] + p[1:].lower())
    return " ".join(partes)


# ---------------------------------------------------------------- extração de locais

# Onde um nome de local termina: pontuação ou palavra que começa outra parte da frase.
_PARADA = (
    r"NO|NA|NOS|NAS|EM|E|COM|PARA|PELA|PELO|ENTRE|ONDE|QUE|PROXIMO|PROXIMA|PROXIMIDADES|NUMERO|N|BEM"
    r"|ESPECIALMENTE|SENTIDO|ATE|JUNTO|LOCALIZADO|LOCALIZADA|ALTURA|ESQUINA|FRENTE|LADO|REITERANDO|INCLUINDO"
    r"|VISANDO|A|AO|AOS|AS|O|OS|SAINDO|PASSANDO|DESDE|CONFORME|SOBRE|POIS|TENDO|COMO|NESTE|NESTA|DIVERSAS"
)
_PALAVRA = r"[A-Z0-9][A-Z0-9'-]*"
_NOME_SEM_GRUPO = rf"(?:(?!(?:{_PARADA})\b){_PALAVRA})(?:\s+(?!(?:{_PARADA})\b)(?:D[AEO]S?\s+)?{_PALAVRA}){{0,6}}"
_NOME = rf"(?P<nome>{_NOME_SEM_GRUPO})"

RE_BAIRRO = re.compile(rf"\bBAIRRO\s+(?P<prep>D[AO]S?\s+)?{_NOME}")
# "DOS BAIRROS SANTA ELIZA, GUACURI, NOVA ERA E CAFEZAL"
RE_BAIRROS = re.compile(rf"\bBAIRROS\s+(?P<lista>{_NOME_SEM_GRUPO}(?:\s*(?:,|\bE\b)\s*{_NOME_SEM_GRUPO})*)")
RE_NOME_INICIAL = re.compile(_NOME_SEM_GRUPO)
# Loteamentos citados sem a palavra "bairro": "NO PARQUE DOS CAFEZAIS", "DO JARDIM NOVA ITUPEVA".
RE_LOTEAMENTO = re.compile(
    rf"\b(?:NO|NA|DO|DA|NOS|NAS|DOS|DAS|EM|AO)\s+(?P<pref>PARQUE\s+D[AO]S?|JARDIM|VILA|RESIDENCIAL|CHACARAS|"
    rf"CONDOMINIO|LOTEAMENTO|PORTAL|RECANTO)\s+{_NOME}"
)
RE_VIA = re.compile(
    rf"\b(?P<pref>RUA|AVENIDA|AV\.|ESTRADA MUNICIPAL|ESTRADA|RODOVIA|TRAVESSA|ALAMEDA|VIELA|PRACA|VIA)\s+{_NOME}"
)

# Expressões que parecem local mas não são (revisadas à mão).
NAO_SAO_LOCAIS = {
    "PARQUE DA CIDADE",   # parque municipal, não bairro
    "VIA PUBLICA", "VIA PAVIMENTADA", "PRACA PUBLICA",
    "RUA PRINCIPAL", "AVENIDA PRINCIPAL", "ESTRADA RURAL", "ESTRADAS RURAIS",
}
# Nome de bairro logo depois destas palavras é nome de prédio ou serviço ("HOSPITAL NOVA ERA").
RE_ESTABELECIMENTO = re.compile(
    r"\b(?:HOSPITAL|ESCOLA|EMEB|CEMEB|UBS|POSTO|CRECHE|IGREJA|EMPRESA|ASSOCIACAO|CLUBE)\s+$")
# Última palavra que não fecha nome de bairro ("BAIRROS DO MUNICÍPIO" não é o bairro "Do Município").
NOMES_INVALIDOS = re.compile(r"^(DE|DA|DO|DAS|DOS|MUNICIPAL|MUNICIPAIS|MUNICIPIO|CIDADE|PUBLICA|PUBLICAS|CENTRO|LOCAL|S)$")

# Uniões de grafias conferidas à mão: chave normalizada -> chave canônica.
# Só entra aqui o que foi verificado; na dúvida, os nomes ficam separados. Começa vazio.
APELIDOS: dict[str, str] = {}


def extrair_locais(texto: str, bairros_conhecidos: set[str] | None = None) -> list[dict]:
    """Locais citados no texto: [{'id', 'tipo': 'bairro'|'via', 'chave', 'nome'}], sem repetição.
    `bairros_conhecidos` (chaves normalizadas, de duas palavras ou mais) acha bairros citados
    sem a palavra 'bairro', fora dos trechos já reconhecidos como rua ou bairro."""
    orig, n = _alinhado(texto)
    achados: dict[str, dict] = {}
    trechos: list[tuple[int, int]] = []

    def add(tipo: str, ini: int, fim: int, exibir: str | None = None) -> None:
        nome_n = n[ini:fim].strip()
        if nome_n in NAO_SAO_LOCAIS or re.match(r"^D[AO]S? BAIRRO", nome_n.split(" ", 1)[-1]):
            return
        ultimo = nome_n.split()[-1]
        if NOMES_INVALIDOS.match(ultimo if tipo == "bairro" else nome_n):
            return
        # "BAIRROS DO MUNICÍPIO DE ITUPEVA", "BAIRROS DA CIDADE": a cidade toda, não um bairro
        if tipo == "bairro" and re.match(r"^(?:D[AO]S?\s+)?(?:MUNICIPIO|CIDADE)\b", nome_n):
            return
        trechos.append((ini, fim))
        chave = APELIDOS.get(nome_n, nome_n)
        id_ = slug(chave) if tipo == "bairro" else "via-" + slug(chave)
        achados.setdefault(id_, {"id": id_, "tipo": tipo, "chave": chave,
                                 "nome": exibir or nome_bonito(orig[ini:fim].strip())})

    for m in RE_BAIRRO.finditer(n):
        # "BAIRRO DA MINA": chave "MINA", exibido "Bairro da Mina"
        exibir = nome_bonito(orig[m.start():m.end("nome")]) if m.group("prep") else None
        add("bairro", m.start("nome"), m.end("nome"), exibir)
    for m in RE_BAIRROS.finditer(n):
        ini = m.start("lista")
        for parte in re.split(r"\s*(?:,|\bE\b)\s*", m.group("lista")):
            pos = n.find(parte, ini)
            nm = RE_NOME_INICIAL.match(parte)
            if parte and pos >= 0 and nm:
                add("bairro", pos, pos + nm.end())
                ini = pos + len(parte)
    for m in RE_LOTEAMENTO.finditer(n):
        add("bairro", m.start("pref"), m.end("nome"))
    for m in RE_VIA.finditer(n):
        if m.group("pref") == "AV.":
            nome = m.group("nome")
            chave = APELIDOS.get(f"AVENIDA {nome}", f"AVENIDA {nome}")
            id_ = "via-" + slug(chave)
            achados.setdefault(id_, {"id": id_, "tipo": "via", "chave": chave,
                                     "nome": nome_bonito("Avenida " + orig[m.start("nome"):m.end("nome")])})
            trechos.append((m.start(), m.end()))
        else:
            add("via", m.start("pref"), m.end("nome"))

    for chave in sorted(bairros_conhecidos or (), key=len, reverse=True):
        if len(chave.split()) < 2:
            continue  # nomes de uma palavra ("MINA", "MEDEIROS") só com a palavra "bairro" antes
        for m in re.finditer(rf"\b{re.escape(chave)}\b", n):
            if any(a <= m.start() < b or a < m.end() <= b for a, b in trechos):
                continue  # dentro de um nome já reconhecido (rua, ou bairro maior)
            if RE_ESTABELECIMENTO.search(n[:m.start()]):
                continue  # "HOSPITAL NOVA ERA" é o nome de um prédio, não prova de que o pedido é no bairro
            add("bairro", m.start(), m.end())
            break
    return sorted(achados.values(), key=lambda a: (a["tipo"], a["chave"]))


# ---------------------------------------------------------------- temas

TEMAS = [
    ("iluminacao", "Iluminação pública",
     r"ILUMINACAO|LAMPADA|LUMINARIA|\bPOSTES?\b|BRACOS? DE (LUZ|ILUMINACAO)|\bLED\b"),
    ("pavimentacao", "Buracos, asfalto e estradas de terra",
     # "limpeza de guias e sarjetas" é limpeza; só construção de guias conta como pavimentação
     r"BURACO|ASFALT|PAVIMENT|RECAPE|CASCALH|PATROL|NIVELAMENTO|ESTRADAS? DE TERRA"
     r"|(CONSTRUCAO|IMPLANTACAO|INSTALACAO|EXECUCAO) DE GUIAS"),
    ("drenagem", "Drenagem e águas de chuva",
     r"BUEIRO|BOCAS? DE LOBO|GALERIA|AGUAS PLUVIAIS|DRENAGEM|CANALETA|ESCOAMENTO|ALAGAMENTO|ENCHENTE"),
    ("limpeza", "Limpeza, mato e poda",
     r"LIMPEZA|ROCAGEM|ROCADA|CAPINA|\bPODA\b|\bMATO\b|ENTULHO|\bLIXO\b|CORTE DE GRAMA|DESOBSTRUCAO"),
    ("transito", "Trânsito e sinalização",
     r"LOMBADA|REDUTOR(ES)? DE VELOCIDADE|FAIXAS? DE PEDESTRES?|SINALIZACAO|SEMAFORO|TRANSITO|ESTACIONAMENTO"),
    ("transporte", "Ônibus e pontos de ônibus",
     r"ONIBUS|TRANSPORTE COLETIVO|\bABRIGOS?\b"),
    ("lazer", "Praças, parques e esporte",
     r"\bPRACAS?\b|PARQUINHO|PLAYGROUND|\bQUADRAS?\b|ACADEMIA AO AR LIVRE|AREA DE LAZER|CAMPO DE FUTEBOL|ARENINHA"
     r"|GRAMA SINTETICA"),
    ("calcadas", "Calçadas e acessibilidade",
     r"CALCADA|ACESSIBILIDADE|\bRAMPAS?\b|\bGRADI[LS]\b|GRADES? DE PROTECAO|ESCADA"),
    ("saude", "Saúde", r"\bUBS\b|SAUDE|MEDIC[OA]|FISIOTERAPIA|HOSPITAL|POSTO DE SAUDE"),
    ("educacao", "Escolas e creches", r"ESCOLA|\bCEMEB\b|\bEMEB\b|CRECHE|MATRICULA|ENSINO"),
    ("seguranca", "Segurança", r"CAMERAS?|MONITORAMENTO|GUARDA CIVIL|\bRONDA|POLICIAMENTO"),
    ("agua_esgoto", "Água e esgoto", r"ESGOTO|SABESP|ABASTECIMENTO DE AGUA|FALTA DE AGUA|VAZAMENTO"),
]
_TEMAS = [(i, re.compile(p)) for i, _, p in TEMAS]

RE_REITERA = re.compile(r"\bREITER(A|AN|ANDO|ADO|ADA|ACAO)\b")


def temas(texto: str) -> list[str]:
    n = normalizar(texto)
    return [i for i, p in _TEMAS if p.search(n)]


def diz_que_reitera(texto: str) -> bool:
    """A própria ata diz que o pedido é reiterado ('REITERANDO ...')."""
    return bool(RE_REITERA.search(normalizar(texto)))


# ---------------------------------------------------------------- cruzamento


def cruzar(materias: list[dict], data_da_sessao: dict[int, str]) -> list[dict]:
    """Pedidos repetidos: mesmo local + mesmo tema, em pelo menos duas datas diferentes.

    `materias`: itens com 'id', 'locais' (ids), 'temas' (ids) e 'ocorrencias' (com 'sessao').
    A data de cada matéria é a da primeira sessão em que aparece. Devolve uma lista de
    {'local', 'tema', 'materias' (ids em ordem de data), 'datas'}."""
    from datetime import datetime

    def data(m):
        return min(datetime.strptime(data_da_sessao[o["sessao"]], "%d/%m/%Y") for o in m["ocorrencias"])

    grupos: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for m in materias:
        for loc in m.get("locais", []):
            for tema in m.get("temas", []):
                grupos[(loc, tema)].append(m)

    saida = []
    for (loc, tema), ms in grupos.items():
        ms = sorted(ms, key=data)
        datas = sorted({data(m) for m in ms})
        if len(datas) >= 2:
            saida.append({"local": loc, "tema": tema, "materias": [m["id"] for m in ms],
                          "datas": [d.strftime("%d/%m/%Y") for d in datas]})
    return sorted(saida, key=lambda r: (r["local"], r["tema"]))


# ---------------------------------------------------------------- tudo junto (usado por gerar_dados_site.py)

TIPOS_DE_PEDIDO = {"INDICACAO", "REQUERIMENTO"}  # só pedidos entram no cruzamento de repetições


def anotar(materias: list[dict], data_da_sessao: dict[int, str]) -> dict:
    """Acrescenta 'locais', 'temas' e 'reitera' a cada matéria (no próprio dicionário) e devolve
    {'locais', 'temas', 'recorrencias'} para o JSON do site.

    Duas passadas: a primeira junta os bairros citados de forma explícita ("bairro X",
    "Jardim X"); a segunda procura esses nomes também onde o texto não diz "bairro"."""
    conhecidos = {a["chave"] for m in materias for a in extrair_locais(m["texto"]) if a["tipo"] == "bairro"}
    por_id: dict[str, dict] = {}
    for m in materias:
        achados = extrair_locais(m["texto"], conhecidos)
        m["locais"] = [a["id"] for a in achados]
        m["temas"] = temas(m["texto"])
        m["reitera"] = diz_que_reitera(m["texto"])
        for a in achados:
            local = por_id.setdefault(a["id"], {"id": a["id"], "tipo": a["tipo"], "nome": a["nome"], "materias": []})
            local["materias"].append(m["id"])
    pedidos = [m for m in materias if m["tipo"] in TIPOS_DE_PEDIDO]
    return {
        "locais": sorted(por_id.values(), key=lambda l: (l["tipo"], normalizar(l["nome"]))),
        "temas": [{"id": i, "nome": nome} for i, nome, _ in TEMAS],
        "recorrencias": cruzar(pedidos, data_da_sessao),
    }
