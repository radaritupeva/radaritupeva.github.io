"""Votação nominal de requerimento (antes da Ordem do Dia) e item da Ordem do Dia sem número na ata.
Trechos reais das atas 266 (04/11/2025) e 247 (16/04/2025), resumidos. Rodar com:
    C:\\Tools\\python-envs\\itupeva\\Scripts\\python.exe -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scraper"))

from poc_vereador import analisar_ata  # noqa: E402

# Ata 266, resumida: requerimento com votação nominal, depois o primeiro item da Ordem do Dia (sem votação).
ATA_266 = (
    "A SECRETÁRIA: REQUERIMENTO Nº. 162/2025, DE AUTORIA DOS NOBRES VEREADORES SIGNATÁRIOS, CONVOCANDO O "
    "ILUSTRISSIMO. SENHOR. CLAUDINEI XAVIER, COMANDANTE DA GUARDA CIVIL MUNICIPAL DE ITUPEVA, PARA COMPARECER "
    "A ESTA CASA DE LEIS E PRESTAR INFORMAÇÕES DE SUA ALÇADA. O PRESIDENTE: COM A PALAVRA O PRIMEIRO "
    "SIGANATÁRIO O VEREADOR JOTA JUNIOR, TODA SUA FALA ESTA GRAVADA NESTA CASA DE LEIS. O PRESIDENTE: "
    "SOLICITO À SENHORA SECRETÁRIA QUE DECLINE OS NOMES DOS SENHORES VEREADORES, QUE DEVERÃO ANUNCIAR SEUS "
    "VOTOS APENAS DIZENDO APROVO, REJEITO OU ME ABSTENHO. A SECRETÁRIA: CÉSAR ADRIANI FARALI - MDB (AUSENTE); "
    "EDUARDO RODRIGO CUSTÓDIO - PL (APROVO); EVERALDO MOREIRA DE FREITAS - PSD (APROVO); EZEQUIEL ALVES DE "
    "OLIVEIRA - PSD (APROVO); FRANCISCO RODRIGO DA COSTA - MDB (APROVO); GELZILEIDE DE ARAUJO MOURA - "
    "REPUBLICANOS (APROVO); JOEL DA CONCEIÇÃO SILVA - PSD (APROVO); JOSÉ CIRINEU FILHO - PL (APROVO); "
    "JULIANE CAROLINE PAVAN ALBUQUERQUE - REPUBLICANOS (APROVO); MARCIO ALVES DOS SANTOS - REPUBLICANOS "
    "(AUSENTE); OSVANDO FERREIRA DOS SANTOS - MDB (APROVO) E VINCENZO EPIFANIO JUNIOR - UNIÃO (APROVO). "
    "O PRESIDENTE: APROVADO POR UNANIMIDADE DE 10 (DEZ) VOTOS. "
    "O PRESIDENTE: PRIMEIRO ITEM DA ORDEM DO DIA, TURNO ÚNICO DE DISCUSSÃO E VOTAÇÃO AO PROJETO DE LEI Nº 1.900. "
    "O PRESIDENTE: EM DISCUSSÃO, CONTINUA EM DISCUSSÃO, EM VOTAÇÃO. O PRESIDENTE: APROVADO POR UNANIMIDADE. "
    "O PRESIDENTE: DECLARO ENCERRADA A ORDEM DO DIA."
)

# Requerimento sem votação nominal: só a frase "EM VOTAÇÃO ... APROVADO POR UNANIMIDADE" (sem chamada de votos).
ATA_SEM_VOTACAO = (
    "A SECRETÁRIA: REQUERIMENTO Nº 66/2025, DE AUTORIA DA NOBRE VEREADORA JOSI MOURA, SOLICITANDO AO GOVERNADOR "
    "DO ESTADO DE SÃO PAULO, INFORMAÇÕES SOBRE A DISPONIBILIBILIZAÇÃO DE TRANSPORTE ESCOLAR PARA OS ALUNOS DA "
    "ESCOLA ESTADUAL TERRA BRASILIS. O PRESIDENTE: COM A PALAVRA A AUTORA DO REQUERIMENTO A VEREADORA JOSI MOURA. "
    "O PRESIDENTE: EM VOTAÇÃO O REQUERIMENTO FOI APROVADO POR UNANIMIDADE DE 11 (ONZE) VOTOS. "
    "O PRESIDENTE: SEGUNDO ITEM DA ORDEM DO DIA, TURNO ÚNICO DE DISCUSSÃO E VOTAÇÃO AO PROJETO DE LEI Nº 2.000."
)

# Ata 247, resumida: primeira votação sem "PRIMEIRO ITEM DA ORDEM DO DIA" (item sem número), com votos nominais;
# o segundo item é numerado.
ATA_247 = (
    "O PRESIDENTE: TURNO ÚNICO DE DISCUSSÃO E VOTAÇÃO AO PROJETO DE EMENDA SUPRESSIVA Nº 01, DE AUTORIA DA MESA "
    "DIRETORA, QUE SUPRIME DISPOSITIVOS DO PROJETO DE LEI COMPLEMENTAR Nº 658. O PRESIDENTE: EM DISCUSSÃO, "
    "CONTINUA EM DISCUSSÃO, EM VOTAÇÃO. O PRESIDENTE: SOLICITO À SENHORA SECRETÁRIA QUE DECLINE OS NOMES DOS "
    "SENHORES VEREADORES, QUE DEVERÃO ANUNCIAR SEUS VOTOS APENAS DIZENDO APROVO, REJEITO OU ME ABSTENHO. "
    "A SECRETÁRIA: CÉSAR ADRIANI FARALI - MDB (APROVO); EDUARDO RODRIGO CUSTÓDIO - PL (REJEITO); "
    "EVERALDO MOREIRA DE FREITAS - PSD (APROVO). O PRESIDENTE: APROVADO POR 09 (NOVE) VOTOS. "
    "O PRESIDENTE: SEGUNDO ITEM DA ORDEM DO DIA, TURNO ÚNICO DE DISCUSSÃO E VOTAÇÃO AO PROJETO DE LEI "
    "COMPLEMENTAR Nº 658. O PRESIDENTE: EM VOTAÇÃO. O PRESIDENTE: APROVADO POR UNANIMIDADE DE 11 (ONZE) VOTOS."
)


class TestVotacaoRequerimento(unittest.TestCase):
    def test_requerimento_com_votacao_nominal_antes_do_primeiro_item(self):
        a = analisar_ata(ATA_266)
        self.assertEqual(len(a["requerimentos"]), 1)
        req = a["requerimentos"][0]
        self.assertEqual(req["numero"], "162/2025")
        self.assertEqual(len(req["votacao_nominal"]), 12)
        self.assertEqual(req["votacao_nominal"][0]["nome_na_ata"], "CÉSAR ADRIANI FARALI")
        self.assertEqual(req["votacao_nominal"][0]["voto"], "AUSENTE")
        self.assertEqual(req["votacao_nominal"][-1]["nome_na_ata"], "VINCENZO EPIFANIO JUNIOR")
        self.assertEqual(req["votacao_nominal"][-1]["voto"], "APROVO")
        self.assertEqual(req["resultado_votacao"], "APROVADO POR UNANIMIDADE DE 10 (DEZ) VOTOS")
        # o item seguinte não herda os votos do requerimento
        self.assertEqual(len(a["ordem_do_dia"]), 1)
        self.assertEqual(a["ordem_do_dia"][0]["ordem"], "PRIMEIRO")
        self.assertEqual(a["ordem_do_dia"][0]["votacao_nominal"], [])

    def test_requerimento_sem_votacao_nominal_tem_lista_vazia(self):
        a = analisar_ata(ATA_SEM_VOTACAO)
        self.assertEqual(len(a["requerimentos"]), 1)
        self.assertEqual(a["requerimentos"][0]["votacao_nominal"], [])
        self.assertEqual(a["requerimentos"][0]["resultado"], "APROVADO POR UNANIMIDADE DE 11 (ONZE) VOTOS")
        self.assertEqual(a["ordem_do_dia"][0]["ordem"], "SEGUNDO")

    def test_item_sem_numero_na_ata(self):
        a = analisar_ata(ATA_247)
        itens = a["ordem_do_dia"]
        self.assertEqual(len(itens), 2)
        self.assertIsNone(itens[0]["ordem"])
        self.assertEqual(itens[0]["posicao"], 1)
        self.assertTrue(itens[0]["descricao"].startswith("AO PROJETO DE EMENDA SUPRESSIVA Nº 01"))
        self.assertEqual([v["voto"] for v in itens[0]["votacao_nominal"]], ["APROVO", "REJEITO", "APROVO"])
        self.assertEqual(itens[0]["votacao_nominal"][1]["nome_na_ata"], "EDUARDO RODRIGO CUSTÓDIO")
        self.assertEqual(itens[1]["ordem"], "SEGUNDO")
        self.assertEqual(itens[1]["votacao_nominal"], [])


if __name__ == "__main__":
    unittest.main()
