"""Testes da chamada nominal (critério de presença) e do validador usado antes do deploy. Rodar com:
    C:\\Tools\\python-envs\\itupeva\\Scripts\\python.exe -m unittest discover -s tests -v
"""
import copy
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scraper"))

from poc_vereador import Parlamentar, analisar_ata, casa_nome, ler_chamada, ler_votos  # noqa: E402
from validar_dados import validar  # noqa: E402

DADOS = RAIZ / "site" / "dados" / "radar.json"


class TestChamada(unittest.TestCase):
    def test_chamada_da_ordem_do_dia(self):  # ata de 06/10/2026, resumida
        t = ("VERIFICAÇÃO DE PRESENÇA DOS SENHORES VEREADORES, ATRAVÉS DE CHAMADA, PARA O INÍCIO DA ORDEM DO DIA. "
             "A SECRETÁRIA: CÉSAR ADRIANI FARALI - MDB (PRESENTE); EZEQUIEL ALVES DE OLIVEIRA - PSD (AUSENTE) "
             "E JOEL DA CONCEIÇÃO SILVA - PL (AUSENTE). O PRESIDENTE: HAVENDO QUÓRUM...")
        self.assertEqual([(e["nome_na_ata"], e["marca"]) for e in ler_chamada(t)],
                         [("CÉSAR ADRIANI FARALI", "PRESENTE"), ("EZEQUIEL ALVES DE OLIVEIRA", "AUSENTE"),
                          ("JOEL DA CONCEIÇÃO SILVA", "AUSENTE")])

    def test_secretario_e_parentese_faltando(self):  # ata de 01/09/2026, resumida
        t = ("VERIFICAÇÃO DE PRESENÇA DOS SENHORES VEREADORES, ATRAVÉS DE CHAMADA, PARA O INÍCIO DA ORDEM DO DIA. "
             "O SECRETÁRIO: JOSÉ CIRINEU FILHO - PL (PRESENTE); MARCIO ALVES DOS SANTOS - REPUBLICANOS (AUSENTE; "
             "MARCO ANTONIO MARCHI - PSD (PRESENTE). O SECRETÁRIO: SENHOR PRESIDENTE, 9 VEREADORES. O PRESIDENTE: OK.")
        self.assertEqual([(e["nome_na_ata"], e["marca"]) for e in ler_chamada(t)],
                         [("JOSÉ CIRINEU FILHO", "PRESENTE"), ("MARCIO ALVES DOS SANTOS", "AUSENTE"),
                          ("MARCO ANTONIO MARCHI", "PRESENTE")])

    def test_parentese_duplicado(self):  # erro de digitação "((PRESENTE)" da sessão 253 (2025), resumida
        t = ("VERIFICAÇÃO DE PRESENÇA DOS SENHORES VEREADORES, ATRAVÉS DE CHAMADA, PARA O INÍCIO DA ORDEM DO DIA. "
             "A SECRETÁRIA: FULANO DE TAL - UNIÃO ((PRESENTE); CÉSAR ADRIANI FARALI - MDB (PRESENTE) E JOEL DA CONCEIÇÃO SILVA - PL (AUSENTE). "
             "O PRESIDENTE: HAVENDO QUÓRUM...")
        self.assertEqual([(e["nome_na_ata"], e["marca"]) for e in ler_chamada(t)],
                         [("FULANO DE TAL", "PRESENTE"), ("CÉSAR ADRIANI FARALI", "PRESENTE"),
                          ("JOEL DA CONCEIÇÃO SILVA", "AUSENTE")])

    def test_sem_chamada(self):
        self.assertIsNone(ler_chamada("AUDIÊNCIA PÚBLICA SOBRE O ORÇAMENTO. O PRESIDENTE: ABERTA A AUDIÊNCIA."))


class TestVotos(unittest.TestCase):
    def test_voto_sem_partido(self):  # ata de 24/02/2026
        v = ler_votos(" CÉSAR ADRIANI FARALI (APROVO); OSVANDO FERREIRA DOS SANTOS (APROVO) E VINCENZO EPIFANIO JUNIOR (AUSENTE)")
        self.assertEqual([(x["nome_na_ata"], x["voto"]) for x in v],
                         [("CÉSAR ADRIANI FARALI", "APROVO"), ("OSVANDO FERREIRA DOS SANTOS", "APROVO"),
                          ("VINCENZO EPIFANIO JUNIOR", "AUSENTE")])

    def test_voto_com_parentese_duplicado(self):
        v = ler_votos(" CÉSAR ADRIANI FARALI - MDB ((APROVO); OSVANDO FERREIRA DOS SANTOS ((AUSENTE)")
        self.assertEqual([(x["nome_na_ata"], x["partido_na_ata"], x["voto"]) for x in v],
                         [("CÉSAR ADRIANI FARALI", "MDB", "APROVO"), ("OSVANDO FERREIRA DOS SANTOS", None, "AUSENTE")])

    def test_nova_chamada_no_meio_do_item_nao_corta_a_votacao(self):  # ata de 30/06/2026, resumida
        t = ("O PRESIDENTE: SEGUNDO ITEM DA ORDEM DO DIA TURNO ÚNICO AO PROJETO DE LEI COMPLEMENTAR Nº 682. "
             "O PRESIDENTE: SOLICITO A PRIMEIRA SECRETÁRIA QUE PROCEDA A VERIFICAÇÃO DE PRESENÇA DOS SENHORES "
             "VEREADORES, ATRAVÉS DE CHAMADA, PARA CONTINUAR A ORDEM DO DIA. A SECRETÁRIA: JOSI - PL (PRESENTE). "
             "O PRESIDENTE: SOLICITO À SENHORA SECRETÁRIA QUE DECLINE OS NOMES DOS SENHORES VEREADORES, QUE DEVERÃO "
             "ANUNCIAR SEUS VOTOS APENAS DIZENDO APROVO. A SECRETÁRIA: CÉSAR ADRIANI FARALI - MDB (APROVO). "
             "O PRESIDENTE: APROVO POR UNANIMIDADE DE 1 (UM) VOTO. O PRESIDENTE: ENCERRADA A ORDEM DO DIA SOLICITO "
             "A VERIFICAÇÃO DE PRESENÇA DOS SENHORES VEREADORES, ATRAVÉS DE CHAMADA.")
        item = analisar_ata(t)["ordem_do_dia"][0]
        self.assertEqual([x["voto"] for x in item["votacao_nominal"]], ["APROVO"])
        self.assertEqual(item["resultado"], "APROVO POR UNANIMIDADE DE 1 (UM) VOTO")


class TestNomes(unittest.TestCase):
    def setUp(self):
        self.eduardo = Parlamentar(1, "Duzinho", "PL", True, "Eduardo Rodrigo Custódio")
        self.ezequiel = Parlamentar(2, "Ezequiel", "PSD", True, "Ezequiel Alves de Oliveira")

    def test_nome_e_sobrenome_do_nome_civil(self):  # ata: "EDUARDO CUSTÓDIO" e o erro "EDUARDO CÚSTODIO"
        self.assertTrue(casa_nome("EDUARDO CUSTÓDIO", self.eduardo))
        self.assertTrue(casa_nome("EDUARDO CÚSTODIO", self.eduardo))
        self.assertFalse(casa_nome("EDUARDO CUSTÓDIO", self.ezequiel))

    def test_palavras_fora_de_ordem_ou_a_mais_nao_bastam(self):
        self.assertFalse(casa_nome("CUSTÓDIO EDUARDO SANTOS", self.eduardo))
        self.assertFalse(casa_nome("EDUARDO PEREIRA CUSTÓDIO", self.eduardo))


@unittest.skipUnless(DADOS.exists(), "rode antes scraper/gerar_dados_site.py")
class TestValidarDados(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(DADOS.read_text(encoding="utf-8"))

    def test_dados_atuais_sao_validos(self):
        self.assertEqual(validar(self.d), [])

    def test_estrutura_vazia_e_recusada(self):
        for chave in ("materias", "sessoes"):
            d = copy.deepcopy(self.d)
            d[chave] = []
            self.assertTrue(any("vazia" in e for e in validar(d)), chave)
        self.assertTrue(validar({}))

    def test_dado_sem_fonte_e_recusado(self):
        d = copy.deepcopy(self.d)
        d["materias"][0]["ocorrencias"][0]["fonte"] = None
        self.assertTrue(any("link da fonte" in e for e in validar(d)))

    def test_poucos_vereadores_e_recusado(self):
        d = copy.deepcopy(self.d)
        d["vereadores"] = d["vereadores"][:3]
        self.assertTrue(validar(d))


if __name__ == "__main__":
    unittest.main()
