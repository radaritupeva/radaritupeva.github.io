"""Confere a estrutura de site/dados/radar.json antes da publicação.

É a última barreira do deploy automático: se faltar alguma parte, se uma lista vier
vazia ou se algum dado vier sem link para a fonte oficial, o script termina com
código 1 e o site publicado continua na versão anterior.

Uso:
    python scraper/validar_dados.py [caminho do JSON]
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / "site"
ARQUIVO = SITE / "dados" / "radar.json"

MIN_VEREADORES = 9  # Itupeva tem 13 cadeiras
CHAVES = {
    "gerado_em": str, "periodo": dict, "fonte_base": str, "grupos": list, "regras": list, "vereadores": list,
    "sessoes": list, "materias": list, "votacoes": list, "alertas": list, "locais": list, "temas": list,
    "recorrencias": list,
}


def _url(x) -> bool:
    return isinstance(x, str) and x.startswith(("http://", "https://"))


def validar(d: dict) -> list[str]:
    """Lista de problemas encontrados; vazia quando o arquivo pode ser publicado."""
    erros: list[str] = []
    for chave, tipo in CHAVES.items():
        if not isinstance(d.get(chave), tipo):
            erros.append(f"chave '{chave}' ausente ou com tipo errado")
    if erros:
        return erros

    if len(d["vereadores"]) < MIN_VEREADORES:
        erros.append(f"só {len(d['vereadores'])} vereadores (mínimo {MIN_VEREADORES})")
    for nome in ("sessoes", "materias"):
        if not d[nome]:
            erros.append(f"lista '{nome}' vazia")
    if len(d["grupos"]) != 5:
        erros.append(f"{len(d['grupos'])} grupos de matérias (esperado 5)")
    if not {"inicio", "fim"} <= set(d["periodo"]):
        erros.append("período sem início ou fim")

    cods = {v.get("cod") for v in d["vereadores"]}
    for v in d["vereadores"]:
        if not v.get("nome") or not _url(v.get("fonte")):
            erros.append(f"vereador {v.get('cod')} sem nome ou sem link da fonte")
        foto = v.get("foto")  # opcional: sem foto, o site mostra as iniciais
        if foto is not None and (not _url(foto.get("fonte")) or not (SITE / str(foto.get("arquivo"))).is_file()):
            erros.append(f"vereador {v.get('cod')}: foto sem link da fonte ou arquivo ausente")

    sessoes = {s.get("cod"): s for s in d["sessoes"]}
    deliberativas = [s for s in d["sessoes"] if s.get("deliberativa")]
    if d["sessoes"] and not deliberativas:
        erros.append("nenhuma sessão ordinária ou extraordinária")
    for s in d["sessoes"]:
        rot = f"sessão {s.get('cod')} ({s.get('data')})"
        if not _url(s.get("fonte")):
            erros.append(f"{rot} sem link da fonte")
        if s.get("presenca_fonte") not in ("ata", "sapl"):
            erros.append(f"{rot} sem fonte de presença definida")
        if s.get("presenca_fonte") == "ata" and not _url(s.get("ata")):
            erros.append(f"{rot}: presença pela ata, mas sem link da ata")
        if s.get("deliberativa") and not s.get("presentes"):
            erros.append(f"{rot}: nenhum vereador presente")
        if not set(s.get("presentes", [])) <= cods:
            erros.append(f"{rot}: presença com vereador desconhecido")

    grupos = {g.get("id") for g in d["grupos"]}
    materias = {m.get("id") for m in d["materias"]}
    for m in d["materias"]:
        rot = f"matéria {m.get('id')}"
        if m.get("grupo") not in grupos:
            erros.append(f"{rot} com grupo desconhecido")
        if m.get("vereador") is not None and m["vereador"] not in cods:
            erros.append(f"{rot} com vereador desconhecido")
        if not set(m.get("coautores", [])) <= cods or (m.get("coautores") and m.get("vereador") is None):
            erros.append(f"{rot} com coautor desconhecido ou sem autor principal")
        if not m.get("ocorrencias"):
            erros.append(f"{rot} sem sessão de origem")
        for o in m.get("ocorrencias", []):
            if not _url(o.get("fonte")) or o.get("sessao") not in sessoes:
                erros.append(f"{rot}: ocorrência sem link da fonte ou com sessão desconhecida")

    for vt in d["votacoes"]:
        rot = f"votação da sessão {vt.get('sessao')}, item {vt.get('item')}"
        if not _url(vt.get("fonte")) or vt.get("sessao") not in sessoes:
            erros.append(f"{rot} sem link da fonte ou com sessão desconhecida")
        if not vt.get("votos"):
            erros.append(f"{rot} sem votos")
        if any(x.get("vereador") is not None and x["vereador"] not in cods for x in vt.get("votos", [])):
            erros.append(f"{rot} com vereador desconhecido")

    sub = d.get("subsidio")  # opcional: a coleta segue mesmo se a página do subsídio falhar
    if sub is not None and (not _url(sub.get("fonte")) or not sub.get("valores")
                            or any(not isinstance(x.get("ano"), int) or not x.get("valor") for x in sub["valores"])):
        erros.append("subsídio sem link da fonte ou sem valores por ano")

    locais = {l.get("id") for l in d["locais"]}
    for r in d["recorrencias"]:
        if r.get("local") not in locais or not set(r.get("materias", [])) <= materias:
            erros.append(f"pedido repetido {r.get('local')}/{r.get('tema')} aponta para local ou matéria inexistente")
    return erros


def main() -> int:
    caminho = Path(sys.argv[1]) if len(sys.argv) > 1 else ARQUIVO
    try:
        d = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        erros = [f"não foi possível ler {caminho}: {e}"]
    else:
        erros = validar(d) if isinstance(d, dict) else ["o arquivo não é um objeto JSON"]
    no_github = os.environ.get("GITHUB_ACTIONS") == "true"
    for e in erros[:50]:
        print(f"::error title=Dados inválidos::{e}" if no_github else f"ERRO: {e}", file=sys.stderr)
    if erros:
        print(f"{len(erros)} problema(s) em {caminho}. O site não deve ser publicado.", file=sys.stderr)
        return 1
    print(f"{caminho.name} válido: {len(d['vereadores'])} vereadores, {len(d['sessoes'])} sessões, "
          f"{len(d['materias'])} matérias, {len(d['votacoes'])} votações nominais.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
