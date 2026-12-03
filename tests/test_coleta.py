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

from poc_vereador import ler_chamada  # noqa: E402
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

    def test_sem_chamada(self):
        self.assertIsNone(ler_chamada("AUDIÊNCIA PÚBLICA SOBRE O ORÇAMENTO. O PRESIDENTE: ABERTA A AUDIÊNCIA."))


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
