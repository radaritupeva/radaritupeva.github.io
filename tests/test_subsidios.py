"""Testes da leitura da página de subsídios da Câmara. Rodar com:
    C:\Tools\python-envs\itupeva\Scripts\python.exe -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scraper"))

from subsidios import SubsidioInvalido, coletar, ler_subsidios  # noqa: E402

# Trecho da página oficial (dezembro de 2026)
PAGINA = """<h1>Subsídios de Vereadores e Presidente</h1>
<dl><dt>Ano</dt><dd>	Valor	</dd></dl>
<dl><dt>2017</dt><dd>R$ 10.128,90</dd>
<dt>2023</dt><dd>R$ 10.128,90</dd>
<dt>2016</dt><dd>R$ 4.648,18</dd></dl>"""


class TestSubsidios(unittest.TestCase):
    def test_le_a_lista_do_mais_recente_para_o_mais_antigo(self):
        self.assertEqual(ler_subsidios(PAGINA), [{"ano": 2023, "valor": "R$ 10.128,90"},
                                                 {"ano": 2017, "valor": "R$ 10.128,90"},
                                                 {"ano": 2016, "valor": "R$ 4.648,18"}])

    def test_pagina_diferente_e_recusada(self):
        with self.assertRaises(SubsidioInvalido):
            ler_subsidios("<h1>Página não encontrada</h1>")
        with self.assertRaises(SubsidioInvalido):
            ler_subsidios("<h1>Subsídios de Vereadores e Presidente</h1><p>Em atualização</p>")

    def test_falha_mantem_o_valor_anterior_com_alerta(self):
        class Fora:
            def html(self, url):
                raise OSError("fora do ar")
        anterior = {"fonte": "https://exemplo", "valores": [{"ano": 2023, "valor": "R$ 1,00"}]}
        alertas = []
        self.assertIs(coletar(Fora(), anterior, alertas), anterior)
        self.assertEqual(len(alertas), 1)


if __name__ == "__main__":
    unittest.main()
