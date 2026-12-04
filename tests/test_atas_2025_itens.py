"""Itens da Ordem do Dia de atas de 2025 que o robô deixava de contar (trechos reais, resumidos).
Rodar com:
    C:\\Tools\\python-envs\\itupeva\\Scripts\\python.exe -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scraper"))

from materias import materia_do_item  # noqa: E402
from poc_vereador import analisar_ata  # noqa: E402


class TestCidadeNoTitulo(unittest.TestCase):
    def test_ata_255_cidade_no_meio_do_titulo(self):  # ata de 24/06/2025, item único (2º turno)
        t = ("VERIFICAÇÃO DE PRESENÇA DOS SENHORES VEREADORES. O PRESIDENTE: ÚNICO ITEM DA ORDEM DO DIA "
             "SEGUNDO TURNO DE DISCUSSÃO E VOTAÇÃO AO PROJETO DE EMENDA A LEI - Itupeva -SP ORGÂNICA Nº. 33, "
             "DE AUTORIA DOS VEREADORES SIGNATÁRIOS, QUE ALTERA A REDAÇÃO E ACRESCENTA DISPOSITIVOS. "
             "O PRESIDENTE: EM DISCUSSÃO, NÃO HAVENDO. APROVADO POR UNANIMIDADE DE 11 (ONZE) VOTOS. "
             "O PRESIDENTE: DECLARO ENCERRADA A SESSÃO.")
        a = analisar_ata(t)
        self.assertEqual(len(a["ordem_do_dia"]), 1)
        item = a["ordem_do_dia"][0]
        self.assertEqual(item["ordem"], "ÚNICO")
        m = materia_do_item(item["descricao"])
        self.assertIsNotNone(m)  # antes: None, e o item saía da contagem
        self.assertEqual(m["titulo"], "PROJETO DE EMENDA A LEI ORGÂNICA Nº. 33")
        self.assertEqual(m["tipo_de_autor"], "coletiva")

    def test_titulo_normal_nao_muda(self):
        m = materia_do_item("PRIMEIRO TURNO DE DISCUSSÃO E VOTAÇÃO AO PROJETO DE LEI Nº 1.206, DE AUTORIA DOS VEREADORES MARCO ANTONIO MARCHI E VINCENZO JUBA, QUE DISPÕE SOBRE RUÍDOS")
        self.assertEqual(m["titulo"], "PROJETO DE LEI Nº 1.206")
        self.assertEqual(m["autor_na_ata"], "VEREADORES MARCO ANTONIO MARCHI E VINCENZO JUBA")


if __name__ == "__main__":
    unittest.main()
