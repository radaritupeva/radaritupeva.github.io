"""Votações nominais de atas de 2025 que o robô lia errado. Trechos reais das atas, resumidos. Rodar com:
    C:\\Tools\\python-envs\\itupeva\\Scripts\\python.exe -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scraper"))

from poc_vereador import analisar_ata, ler_votos  # noqa: E402


def item(ordinal: str, corpo: str) -> str:
    return f"O PRESIDENTE: {ordinal} ITEM DA ORDEM DO DIA TURNO ÚNICO DE DISCUSSÃO E VOTAÇÃO. {corpo}"


def nomes_e_votos(votos: list[dict]) -> list[tuple[str, str]]:
    return [(v["nome_na_ata"], v["voto"]) for v in votos]


class TestPresidenteMulher(unittest.TestCase):
    def test_a_presidente_inicia_os_itens(self):  # ata 261 (23/09/2025), resumida
        t = ("A PRESIDENTE: PRIMEIRO ITEM DA ORDEM DO DIA PRIMEIRO TURNO DE DISCUSSÃO E VOTAÇÃO AO PROJETO DE LEI. "
             "A PRESIDENTE: EM DISCUSSÃO, CONTINUA EM DISCUSSÃO, EM VOTAÇÃO. A PRESIDENTE SOLICITO À SENHORA "
             "SECRETÁRIA QUE DECLINE OS NOMES DOS SENHORES VEREADORES, QUE DEVERÃO ANUNCIAR SEUS VOTOS APENAS "
             "DIZENDO, APROVO, REJEITO OU ME ABSTENHO. A SECRETÁRIA: CÉSAR ADRIANI FARALI - MDB (APROVO); "
             "EDUARDO RODRIGO CUSTÓDIO - PL (APROVO); JOSÉ CIRINEU FILHO - PL (APROVO) E VINCENZO EPIFANIO "
             "JUNIOR - UNIÃO (APROVO). A PRESIDENTE: APROVADO POR UNANIMIDADE DE 11 (ONZE) VOTOS. "
             "A PRESIDENTE: SEGUNDO ITEM DA ORDEM DO DIA TURNO ÚNICO DE DISCUSSÃO E VOTAÇÃO AO PROJETO DE MOÇÃO. "
             "A PRESIDENTE: ENCERRADA A ORDEM DO DIA.")
        r = analisar_ata(t)
        self.assertEqual([i["ordem"] for i in r["ordem_do_dia"]], ["PRIMEIRO", "SEGUNDO"])
        self.assertEqual(nomes_e_votos(r["ordem_do_dia"][0]["votacao_nominal"]),
                         [("CÉSAR ADRIANI FARALI", "APROVO"), ("EDUARDO RODRIGO CUSTÓDIO", "APROVO"),
                          ("JOSÉ CIRINEU FILHO", "APROVO"), ("VINCENZO EPIFANIO JUNIOR", "APROVO")])

    def test_o_presidente_continua_valendo(self):  # regressão: ata com presidente homem
        t = item("PRIMEIRO", "O PRESIDENTE: SOLICITO À SENHORA SECRETÁRIA QUE DECLINE OS NOMES, "
                 "QUE DEVERÃO ANUNCIAR SEUS VOTOS. A SECRETÁRIA: CÉSAR ADRIANI FARALI - MDB (APROVO); "
                 "JOSÉ CIRINEU FILHO - PL (REJEITO). O PRESIDENTE: APROVADO POR 1 VOTO. "
                 "O PRESIDENTE: SEGUNDO ITEM DA ORDEM DO DIA")
        r = analisar_ata(t)
        self.assertEqual(len(r["ordem_do_dia"][0]["votacao_nominal"]), 2)


class TestInstrucaoSemSecretaria(unittest.TestCase):
    def test_lista_logo_apos_a_frase_de_instrucao(self):  # ata 240 (18/02/2025), resumida
        t = item("PRIMEIRO",
                 "O PRESIDENTE: SOLICITO À SENHORA SECRETÁRIA QUE DECLINE OS NOMES DOS SENHORES VEREADORES, QUE "
                 "DEVERÃO ANUNCIAR SEUS VOTOS APENAS DIZENDO APROVO O VETO, REJEITO O VETO OU ME ABSTENHO. "
                 "CÉSAR ADRIANI FARALI - MDB (APROVO); EDUARDO RODRIGO CUSTÓDIO - PL (REJEITO); "
                 "JOSÉ CIRINEU FILHO - PL (APROVO); OSVANDO FERREIRA DOS SANTOS - MDB (APROVO) E VINCENZO "
                 "EPIFANIO JUNIOR - UNIÃO (APROVO). O PRESIDENTE: REJEITADO O VETO POR 8 VOTOS. "
                 "O PRESIDENTE: ENCERRADA A ORDEM DO DIA")
        r = analisar_ata(t)
        self.assertEqual(nomes_e_votos(r["ordem_do_dia"][0]["votacao_nominal"]),
                         [("CÉSAR ADRIANI FARALI", "APROVO"), ("EDUARDO RODRIGO CUSTÓDIO", "REJEITO"),
                          ("JOSÉ CIRINEU FILHO", "APROVO"), ("OSVANDO FERREIRA DOS SANTOS", "APROVO"),
                          ("VINCENZO EPIFANIO JUNIOR", "APROVO")])
        self.assertEqual(r["ordem_do_dia"][0]["resultado"], "REJEITADO O VETO POR 8 VOTOS")


class TestSeparadorAusente(unittest.TestCase):
    def test_primeiro_nome_sem_ponto_e_virgula(self):  # ata 253 (11/06/2025), resumida
        lista = ("MARCO ANTONIO MARCHI - PSD (APROVO) CÉSAR ADRIANI FARALI - MDB (APROVO); "
                 "EZEQUIEL ALVES DE OLIVEIRA - PSD (AUSENTE); VINCENZO EPIFANIO JUNIOR - UNIÃO (APROVO). ")
        self.assertEqual(nomes_e_votos(ler_votos(lista)),
                         [("MARCO ANTONIO MARCHI", "APROVO"), ("CÉSAR ADRIANI FARALI", "APROVO"),
                          ("EZEQUIEL ALVES DE OLIVEIRA", "AUSENTE"), ("VINCENZO EPIFANIO JUNIOR", "APROVO")])

    def test_nome_no_meio_sem_separador_antes_de_e(self):  # ata 262 (07/10/2025), resumida
        lista = ("OSVANDO FERREIRA DOS SANTOS - MDB (APROVO) MARCO ANTONIO MARCHI - PSD (APROVO) "
                 "E VINCENZO EPIFANIO JUNIOR - UNIÃO (APROVO). ")
        self.assertEqual([v["nome_na_ata"] for v in ler_votos(lista)],
                         ["OSVANDO FERREIRA DOS SANTOS", "MARCO ANTONIO MARCHI", "VINCENZO EPIFANIO JUNIOR"])

    def test_separador_com_e_continua_funcionando(self):
        lista = "CÉSAR ADRIANI FARALI - MDB (APROVO); JOEL DA CONCEIÇÃO SILVA - PSD (APROVO) E ELOI - PL (APROVO)"
        self.assertEqual([v["nome_na_ata"] for v in ler_votos(lista)],
                         ["CÉSAR ADRIANI FARALI", "JOEL DA CONCEIÇÃO SILVA", "ELOI"])


class TestCidadeNoNome(unittest.TestCase):
    def test_cidade_inserida_no_nome(self):  # ata 243 (27/02/2025): "EZEQUIEL ALVES - Itupeva -SP DE OLIVEIRA"
        lista = ("CÉSAR ADRIANI FARALI - MDB (APROVO); EZEQUIEL ALVES - Itupeva -SP DE OLIVEIRA - PSD (APROVO); "
                 "JOEL DA CONCEIÇÃO SILVA - PSD (APROVO)")
        self.assertEqual([v["nome_na_ata"] for v in ler_votos(lista)],
                         ["CÉSAR ADRIANI FARALI", "EZEQUIEL ALVES DE OLIVEIRA", "JOEL DA CONCEIÇÃO SILVA"])


class TestVotacaoAntesDoPrimeiroItem(unittest.TestCase):
    def test_votacao_antes_do_primeiro_item_nao_cria_item(self):  # ata 266 (04/11/2025): requerimento votado no expediente
        t = ("O PRESIDENTE: COM A PALAVRA O PRIMEIRO SIGNATÁRIO. O PRESIDENTE: SOLICITO À SENHORA SECRETÁRIA QUE "
             "DECLINE OS NOMES, QUE DEVERÃO ANUNCIAR SEUS VOTOS APENAS DIZENDO APROVO, REJEITO OU ME ABSTENHO. "
             "A SECRETÁRIA: CÉSAR ADRIANI FARALI - MDB (APROVO); JOSÉ CIRINEU FILHO - PL (APROVO). "
             "O PRESIDENTE: APROVADO POR UNANIMIDADE DE 2 (DOIS) VOTOS. "
             "O PRESIDENTE: PRIMEIRO ITEM DA ORDEM DO DIA TURNO ÚNICO DE DISCUSSÃO E VOTAÇÃO AO PROJETO DE MOÇÃO.")
        r = analisar_ata(t)
        self.assertEqual(len(r["ordem_do_dia"]), 1)
        self.assertEqual(r["ordem_do_dia"][0]["votacao_nominal"], [])


if __name__ == "__main__":
    unittest.main()
