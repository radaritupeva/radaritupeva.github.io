"""Gera site/dados/radar.json com os dados de TODOS os vereadores ativos.

Lê as fontes uma vez só (lista de parlamentares, sessões e atas), liga cada nome
encontrado a um vereador e classifica cada matéria com classificacao.classificar,
a mesma função para todos.

Uso:
    python scraper/gerar_dados_site.py --desde 01/01/2026   # todas as sessões desde a data
    python scraper/gerar_dados_site.py --sessoes 6          # só as 6 mais recentes

Falha sem gravar nada se os dados vierem incompletos ou inconsistentes.
"""
from __future__ import annotations

import argparse
import os
import json
import re
import sys
import urllib.error
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import poc_vereador as sapl  # noqa: E402
from classificacao import GRUPOS, TIPOS, classificar, regras_para_json, tipo_da_materia  # noqa: E402
import locais  # noqa: E402
import subsidios  # noqa: E402
import fotos  # noqa: E402
from materias import (e_eleicao_da_mesa, materia_do_item, nome_do_autor, separar_autor_adentrado,  # noqa: E402
                      separar_coautores, tipo_de_autor)

SAIDA = sapl.RAIZ / "site" / "dados" / "radar.json"
MAX_SEM_VINCULO = 0.05  # acima disso (votos ou autorias) a leitura das atas está suspeita


def titulo_materia(texto_na_ata: str) -> str | None:
    """Trecho 'PROJETO DE ... Nº X' da descrição, para servir de título. O texto completo também vai no JSON."""
    m = re.search(r"(PROJETO DE [A-ZÀ-Ü ]+?N[º°O.]*\s*[\d.]+(?:/\d{4})?)", texto_na_ata)
    return m.group(1).strip() if m else None


class Materias:
    """Junta as matérias de todas as sessões; a mesma matéria em sessões diferentes vira uma só."""

    def __init__(self, dono, alertas):
        self.por_chave: dict[str, dict] = {}
        self.dono = dono
        self.alertas = alertas
        self.com_autor_vereador = 0
        self.sem_vinculo = 0

    def adicionar(self, chave, tipo, titulo, texto, autor_na_ata, tipo_autor, ocorrencia, extra=None):
        m = self.por_chave.get(chave)
        if m is None:
            vereador, coautores = None, []
            if tipo_autor == "vereador":
                self.com_autor_vereador += 1
                # "MARCIO GALLO E PRIMO DO HORTÊNSIAS": cada nome precisa ser de um vereador, senão ninguém leva
                nomes = separar_coautores(nome_do_autor(autor_na_ata))
                cods = [self.dono(x) for x in nomes]
                if None in cods or len(set(cods)) != len(cods):
                    self.sem_vinculo += 1
                    self.alertas.append(f"Autor sem vínculo com vereador: '{autor_na_ata}' em {titulo}")
                else:
                    vereador, coautores = cods[0], cods[1:]
            grupo, regra = classificar(tipo, texto)  # mesma função para toda matéria, de qualquer autor
            m = self.por_chave[chave] = {
                "id": chave, "tipo": tipo, "tipo_nome": TIPOS[tipo], "titulo": titulo, "texto": texto,
                "autor_na_ata": autor_na_ata, "tipo_de_autor": tipo_autor, "vereador": vereador,
                "coautores": coautores,  # outros vereadores autores da mesma matéria (a ata lista "X E Y")
                "grupo": grupo, "regra": regra, "ocorrencias": [], **(extra or {}),
            }
        repetida = [o for o in m["ocorrencias"]
                    if o["sessao"] == ocorrencia["sessao"] and o["etapa"] == ocorrencia["etapa"]]
        if repetida and ocorrencia["etapa"] == "Ordem do Dia":
            self.alertas.append(f"Sessão {ocorrencia['sessao']}: '{titulo}' aparece em mais de um item da "
                                f"Ordem do Dia com a mesma identificação ({chave}). Conferir a ata.")
        if ocorrencia not in m["ocorrencias"]:
            m["ocorrencias"].append(ocorrencia)
        return m


def gerar(n_sessoes: int = 6, desde: str | None = None) -> dict:
    """Coleta as sessões a partir de `desde` (DD/MM/AAAA) ou, sem data, as `n_sessoes` mais recentes."""
    c = sapl.Cliente(usar_cache=True)
    ativos = [p for p in sapl.listar_parlamentares(c) if p.ativo]
    for p in ativos:
        sapl.completar_parlamentar(c, p)
    nomes_conhecidos = [n for p in ativos for n in (p.nome, p.nome_completo) if n]

    alertas: list[str] = []
    donos: dict[str, int | None] = {}

    def dono(nome_na_fonte: str) -> int | None:
        if nome_na_fonte not in donos:
            achados = [p for p in ativos if sapl.casa_nome(nome_na_fonte, p)]
            if len(achados) > 1:
                alertas.append(f"Nome ambíguo, não atribuído: '{nome_na_fonte}'")
            donos[nome_na_fonte] = achados[0].cod if len(achados) == 1 else None
        return donos[nome_na_fonte]

    sessoes: list[sapl.Sessao] = []
    limite = datetime.strptime(desde, "%d/%m/%Y") if desde else None
    for data in sapl.listar_datas_sessoes(c):  # da mais recente para a mais antiga
        if limite and datetime.strptime(data, "%d/%m/%Y") < limite:
            break
        if not limite and len(sessoes) >= n_sessoes:
            break
        for s in sapl.sessoes_na_data(c, data):
            sapl.detalhar_sessao(c, s)
            sessoes.append(s)
    if not limite:
        sessoes = sessoes[:n_sessoes]
    if not sessoes:
        raise sapl.ColetaInvalida("nenhuma sessão coletada")

    out_sessoes, votacoes = [], []
    materias = Materias(dono, alertas)
    votos_total = votos_sem_vinculo = 0

    def votos_da_votacao(lista: list[dict], onde: str) -> list[dict]:
        """Liga cada voto da ata a um vereador (ou deixa None e alerta). Vale para itens e requerimentos."""
        nonlocal votos_total, votos_sem_vinculo
        votos = []
        for v in lista:
            cod = dono(v["nome_na_ata"])
            votos_total += 1
            if cod is None:
                votos_sem_vinculo += 1
                alertas.append(f"{onde}: voto de '{v['nome_na_ata']}' sem vínculo")
            votos.append({"vereador": cod, "nome_na_ata": v["nome_na_ata"],
                          "partido_na_ata": v["partido_na_ata"], "voto": v["voto"]})
        return votos

    for s in sessoes:
        deliberativa = sapl.norm(s.tipo) in sapl.TIPOS_DELIBERATIVOS
        presentes_sapl = []
        for x in s.presentes:
            cod = dono(x.split("/")[0])
            if cod is None:
                alertas.append(f"Sessão {s.cod}: '{x}' na lista de presença sem vínculo com vereador ativo")
            else:
                presentes_sapl.append(cod)
        if s.presentes and not presentes_sapl and deliberativa:
            # Em sessão ordinária ou extraordinária isso indica leitura quebrada. Em audiência pública
            # a lista pode trazer só convidados ou ex-vereadores (ex.: sessão 283, 01/06/2026).
            raise sapl.ColetaInvalida(f"sessão {s.cod}: nenhum nome da lista de presença foi reconhecido")
        sessao = {
            "cod": s.cod, "data": s.data, "tipo": s.tipo, "deliberativa": deliberativa,
            "titulo_sapl": s.titulo, "fonte": s.url, "ata": s.ata_url,
            # Critério de presença: chamada nominal da Ordem do Dia, na ata. Sem chamada, vale a lista do SAPL.
            "presentes": presentes_sapl, "presenca_fonte": "sapl", "presentes_sapl": presentes_sapl,
        }
        out_sessoes.append(sessao)
        t = sapl.texto_da_ata(c, s.ata_url) if s.ata_url else ""
        if not s.ata_url:
            alertas.append(f"Sessão {s.cod} ({s.data}) sem ata publicada.")
        elif len(t) < 500:
            alertas.append(f"Ata da sessão {s.cod} sem texto extraível: {s.ata_url}")
        a = sapl.analisar_ata(t) if len(t) >= 500 else None
        if a:
            alertas += [f"Sessão {s.cod}: {msg}" for msg in a["alertas"]]

        if deliberativa:
            chamada = a["chamada"] if a else None
            if not chamada:
                alertas.append(f"Sessão {s.cod} ({s.data}): ata sem chamada nominal; presença pela lista do SAPL.")
            else:
                presentes = []
                for e in chamada:
                    cod = dono(e["nome_na_ata"])
                    if cod is None:
                        alertas.append(f"Sessão {s.cod}: '{e['nome_na_ata']}' na chamada sem vínculo com vereador ativo")
                    elif e["marca"] == "PRESENTE" and cod not in presentes:
                        presentes.append(cod)
                reconhecidos = {dono(e["nome_na_ata"]) for e in chamada} - {None}
                if len(reconhecidos) < len(ativos):
                    raise sapl.ColetaInvalida(
                        f"sessão {s.cod}: a chamada da ata tem {len(reconhecidos)} de {len(ativos)} vereadores reconhecidos")
                sessao["presentes"], sessao["presenca_fonte"] = presentes, "ata"
                difere = set(presentes) ^ set(presentes_sapl)
                if difere:
                    alertas.append(f"Sessão {s.cod} ({s.data}): chamada da ata e lista do SAPL diferem para "
                                   f"{', '.join(p.nome for p in ativos if p.cod in difere)}; vale a chamada da ata.")
        if a is None:
            continue
        oc = lambda etapa, resultado=None, item=None: {  # noqa: E731
            "sessao": s.cod, "fonte": s.ata_url, "etapa": etapa, "resultado": resultado, "item": item}

        # Indicações: cada leitura é um pedido; não há como saber se duas leituras são o mesmo pedido.
        pedidos_no_grupo = Counter((i["autor_na_ata"], tuple(i["numeros_do_grupo"])) for i in a["indicacoes"])
        for (autor, nums), qtd in pedidos_no_grupo.items():
            if qtd != len(nums):
                faixa = f"{nums[0]} a {nums[-1]}" if nums else "sem número"
                alertas.append(f"Sessão {s.cod} ({s.data}): indicações {faixa} de {autor}: a ata anuncia "
                               f"{len(nums)} números e traz {qtd} pedidos. O número de cada pedido fica em branco.")
        for k, i in enumerate(a["indicacoes"]):
            nums = i["numeros_do_grupo"]
            qtd = pedidos_no_grupo[(i["autor_na_ata"], tuple(nums))]
            materias.adicionar(
                f"INDICACAO|{s.cod}|{k}", "INDICACAO", "Indicação", i["texto"], i["autor_na_ata"], "vereador",
                oc("Leitura das indicações"),
                {"numero": i["numero"], "numeros_do_grupo": nums,
                 "numero_inferido": i["numero_inferido_pela_ordem"] and len(nums) > 1,
                 "faixa_diverge": {"numeros": len(nums), "pedidos": qtd} if qtd != len(nums) else None})

        for r in a["requerimentos"]:
            coletiva = tipo_de_autor(r["autor_na_ata"]) == "coletiva"
            req = materias.adicionar(
                f"REQUERIMENTO|{r['numero']}", "REQUERIMENTO", f"Requerimento nº {r['numero']}", r["ementa"],
                r["autor_na_ata"], "coletiva" if coletiva else "vereador", oc("Requerimentos", r["resultado"]),
                {"numero": r["numero"]})
            if r["votacao_nominal"]:  # votação nominal antes da Ordem do Dia
                votacoes.append({
                    "sessao": s.cod, "fonte": s.ata_url, "item": None, "item_na_ata": None, "contexto": "requerimento",
                    "materia": req["id"], "titulo": f"Requerimento nº {r['numero']}", "texto_na_ata": r["ementa"],
                    "resultado": r["resultado_votacao"] or r["resultado"],
                    "votos": votos_da_votacao(r["votacao_nominal"], f"Sessão {s.cod}, requerimento {r['numero']}"),
                })

        for ad in a["adentrados"]:
            autor, ementa = separar_autor_adentrado(ad["resto"], nomes_conhecidos)
            tipo_autor = tipo_de_autor(autor) if autor else "nao_informado"
            if autor is None and sapl.norm(ad["resto"]).startswith("VEREADOR"):
                alertas.append(f"Projeto protocolado com autor não reconhecido: {ad['materia']} {ad['resto'][:60]}")
            m = materia_do_item(ad["materia"])
            materias.adicionar(
                m["chave"] if m else ad["materia"], tipo_da_materia(ad["materia"]), ad["materia"],
                f"{ad['materia']}: {ementa}", autor, tipo_autor, oc("Projetos protocolados"),
                {"protocolo": ad["protocolo"]})

        for item in a["ordem_do_dia"]:
            if e_eleicao_da_mesa(item["descricao"]):
                continue  # eleição da Mesa não é matéria: fica fora das contagens (ver materias.py)
            englobada = bool(item.get("englobada"))  # votado em conjunto com outros itens da mesma faixa
            m = materia_do_item(item["descricao"])
            materia_id = None
            if m:
                ocorrencia = oc("Ordem do Dia", item["resultado"], item["posicao"])
                if englobada:
                    ocorrencia["englobada"] = True
                materia_id = materias.adicionar(
                    m["chave"], m["tipo"], m["titulo"], m["texto"], m["autor_na_ata"], m["tipo_de_autor"],
                    ocorrencia)["id"]
            else:
                alertas.append(f"Sessão {s.cod}, item {item['posicao']}: matéria não identificada")
            if not item["votacao_nominal"]:
                continue
            votacoes.append({
                "sessao": s.cod, "fonte": s.ata_url, "item": item["posicao"], "item_na_ata": item["ordem"],
                "contexto": "item", "materia": materia_id, "titulo": titulo_materia(item["descricao"]),
                "texto_na_ata": item["descricao"], "resultado": item["resultado"],
                "votos": votos_da_votacao(item["votacao_nominal"], f"Sessão {s.cod}, item {item['posicao']}"),
                **({"englobada": True} if englobada else {}),
            })

    if votos_total and votos_sem_vinculo / votos_total > MAX_SEM_VINCULO:
        raise sapl.ColetaInvalida(f"{votos_sem_vinculo} de {votos_total} votos sem vínculo com vereador")
    if materias.com_autor_vereador and materias.sem_vinculo / materias.com_autor_vereador > MAX_SEM_VINCULO:
        raise sapl.ColetaInvalida(
            f"{materias.sem_vinculo} de {materias.com_autor_vereador} matérias sem vínculo com o vereador autor")

    lista_materias = list(materias.por_chave.values())
    # Cálculo do Radar: locais, temas e pedidos repetidos (regras em scraper/locais.py).
    cruzamento = locais.anotar(lista_materias, {s["cod"]: s["data"] for s in out_sessoes})

    # Subsídio: cópia da tabela publicada pela Câmara, lida sem cache (a página pode mudar).
    anterior = json.loads(SAIDA.read_text(encoding="utf-8")).get("subsidio") if SAIDA.exists() else None
    subsidio = subsidios.coletar(sapl.Cliente(usar_cache=False), anterior, alertas)

    datas = sorted(datetime.strptime(s["data"], "%d/%m/%Y") for s in out_sessoes)
    return {
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "versao_de_teste": True,
        "periodo": {"inicio": datas[0].strftime("%d/%m/%Y"), "fim": datas[-1].strftime("%d/%m/%Y")},
        "fonte_base": sapl.BASE,
        "grupos": GRUPOS,
        "regras": regras_para_json(),
        "vereadores": [
            {"cod": p.cod, "nome": p.nome, "nome_completo": p.nome_completo, "partido": p.partido, "fonte": p.url,
             "foto": fotos.copiar(c, sapl.BASE, p.cod, alertas)}
            for p in sorted(ativos, key=lambda p: sapl.norm(p.nome))
        ],
        "sessoes": out_sessoes,
        "materias": lista_materias,
        "votacoes": votacoes,
        "locais": cruzamento["locais"],
        "temas": cruzamento["temas"],
        "recorrencias": cruzamento["recorrencias"],
        "subsidio": subsidio,
        "alertas": alertas,
    }


def validar_contra_anterior(novo: dict, forcar: bool) -> None:
    """Uma queda brusca em relação à versão publicada indica falha na coleta."""
    if forcar or not SAIDA.exists():
        return
    antigo = json.loads(SAIDA.read_text(encoding="utf-8"))
    for chave in ("vereadores", "sessoes", "materias"):
        if len(novo[chave]) < 0.8 * len(antigo.get(chave, [])):
            raise sapl.ColetaInvalida(
                f"'{chave}' caiu de {len(antigo[chave])} para {len(novo[chave])}; use --forcar se for esperado"
            )


def main() -> int:
    ap = argparse.ArgumentParser(description="Gera os dados do site.")
    periodo = ap.add_mutually_exclusive_group()
    periodo.add_argument("--desde", metavar="DD/MM/AAAA", help="todas as sessões a partir desta data (ex.: 01/01/2026)")
    periodo.add_argument("--sessoes", type=int, default=6, help="quantas sessões recentes incluir (padrão: 6)")
    ap.add_argument("--forcar", action="store_true", help="ignora a comparação com a versão anterior")
    args = ap.parse_args()
    if args.desde:
        try:
            datetime.strptime(args.desde, "%d/%m/%Y")
        except ValueError:
            ap.error("--desde precisa estar no formato DD/MM/AAAA")
    try:
        dados = gerar(args.sessoes, args.desde)
        validar_contra_anterior(dados, args.forcar)
    except (sapl.ColetaInvalida, urllib.error.URLError) as e:
        print(f"ERRO: coleta inválida, site/dados/radar.json NÃO foi alterado. {e}", file=sys.stderr)
        return 1

    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    tmp = SAIDA.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(SAIDA)

    por_grupo = {g["id"]: 0 for g in GRUPOS}
    for m in dados["materias"]:
        por_grupo[m["grupo"]] += 1
    print(f"{len(dados['vereadores'])} vereadores, {len(dados['sessoes'])} sessões "
          f"({dados['periodo']['inicio']} a {dados['periodo']['fim']}), {len(dados['materias'])} matérias "
          f"{por_grupo}, {len(dados['votacoes'])} votações nominais, {len(dados['alertas'])} alertas")
    sem_local = sum(1 for m in dados["materias"] if m["tipo"] in locais.TIPOS_DE_PEDIDO and not m["locais"])
    print(f"{len(dados['locais'])} locais, {len(dados['recorrencias'])} pedidos repetidos "
          f"(local + tema), {sem_local} pedidos sem local reconhecido")
    no_github = os.environ.get("GITHUB_ACTIONS") == "true"
    for a in dados["alertas"]:
        # No GitHub Actions o alerta vira um aviso visível no resumo da execução.
        print(f"::warning title=Alerta da coleta::{a}" if no_github else f"  alerta: {a}")
    print(f"gravado em {SAIDA} ({SAIDA.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
