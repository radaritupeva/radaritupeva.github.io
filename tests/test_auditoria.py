"""Testes da leitura própria da auditoria (auditoria/auditar_dados.py). Rodar com:
    C:\\Tools\\python-envs\\itupeva\\Scripts\\python.exe -m unittest discover -s tests -v

Os textos marcados como "ata" foram copiados das atas reais de 2026.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "auditoria"))

from auditar_dados import (DIVERGE, PENDENTE, Nomes, Relatorio, autores_da_ata, entradas, ler_ata, norm,
                           numeros_da_faixa)  # noqa: E402

VEREADORES = [
    {"cod": 1, "nome": "Primo do Hortênsia", "nome_completo": "Everaldo Moreira de Freitas"},
    {"cod": 2, "nome": "Ezequiel", "nome_completo": "Ezequiel Alves de Oliveira"},
    {"cod": 3, "nome": "Chicão do Direto", "nome_completo": "Francisco Rodrigues da Costa"},
    {"cod": 4, "nome": "Josi Moura", "nome_completo": "Gelzileide de Araujo Moura"},
    {"cod": 5, "nome": "Juba", "nome_completo": "Vincenzo Epifanio Junior"},
]


class TestFaixas(unittest.TestCase):
    def test_faixas(self):  # ata
        self.assertEqual(numeros_da_faixa("433 A 435"), [433, 434, 435])
        self.assertEqual(numeros_da_faixa("385, 387 E 389"), [385, 387, 389])
        self.assertEqual(numeros_da_faixa("481 E 482"), [481, 482])
        self.assertEqual(numeros_da_faixa("439"), [439])


class TestNomes(unittest.TestCase):
    def setUp(self):
        self.n = Nomes(VEREADORES)

    def test_exato_parlamentar_e_civil(self):
        self.assertEqual(self.n.cod("JOSI MOURA"), 4)
        self.assertEqual(self.n.cod("GELZILEIDE DE ARAÚJO MOURA"), 4)
        self.assertEqual(self.n.aproximados, {})

    def test_nome_com_parenteses(self):  # ata
        self.assertEqual(self.n.cod("EVERALDO (PRIMO DO HORTÊNSIA)"), 1)
        self.assertEqual(self.n.aproximados, {})

    def test_inicio_do_nome_civil_vai_para_pendencias(self):  # ata
        self.assertEqual(self.n.cod("EZEQUIEL ALVES"), 2)
        self.assertIn("EZEQUIEL ALVES", self.n.aproximados)

    def test_grafia_parecida_vai_para_pendencias(self):  # ata
        self.assertEqual(self.n.cod("FRANCISCO RODRIGO DA COSTA"), 3)
        self.assertIn("FRANCISCO RODRIGO DA COSTA", self.n.aproximados)

    def test_palavras_do_nome_civil_e_do_parlamentar_vao_para_pendencias(self):  # ata
        self.assertEqual(self.n.cod("VINCENZO JUBA"), 5)
        self.assertIn("VINCENZO JUBA", self.n.aproximados)

    def test_desconhecido(self):
        self.assertIsNone(self.n.cod("FULANO DE TAL"))
        self.assertEqual(self.n.sem_vinculo["FULANO DE TAL"], 1)


class TestLeituraDaAta(unittest.TestCase):
    def test_entradas_com_e_antes_do_ultimo(self):  # ata
        lista = norm(" CÉSAR ADRIANI FARALI - MDB (AUSENTE); EDUARDO RODRIGO CUSTÓDIO - PL (APROVO) "
                     "E EZEQUIEL ALVES DE OLIVEIRA - PSD (ME ABSTENHO)")
        self.assertEqual(entradas(lista), [("CESAR ADRIANI FARALI", "AUSENTE"), ("EDUARDO RODRIGO CUSTODIO", "APROVO"),
                                           ("EZEQUIEL ALVES DE OLIVEIRA", "ME ABSTENHO")])

    def test_entradas_sem_partido_ou_sem_parentese_final(self):  # atas de 24/02 e 01/09/2026
        lista = norm(" CÉSAR ADRIANI FARALI (APROVO); MARCIO ALVES DOS SANTOS - REPUBLICANOS (AUSENTE; "
                     "OSVANDO FERREIRA DOS SANTOS (APROVO) E VINCENZO EPIFANIO JUNIOR (AUSENTE)")
        self.assertEqual(entradas(lista), [("CESAR ADRIANI FARALI", "APROVO"), ("MARCIO ALVES DOS SANTOS", "AUSENTE"),
                                           ("OSVANDO FERREIRA DOS SANTOS", "APROVO"),
                                           ("VINCENZO EPIFANIO JUNIOR", "AUSENTE")])

    def test_autores(self):  # ata
        self.assertEqual(autores_da_ata("PRESIDENTE MARCÃO MARCHI"), ["MARCAO MARCHI"])
        self.assertEqual(autores_da_ata("JOSI MOURA E DA NOBRE VEREADORA JU ALBUQUERQUE"), ["JOSI MOURA", "JU ALBUQUERQUE"])
        self.assertEqual(autores_da_ata("SIGNATÁRIOS"), [])

    def test_secretario_e_erro_de_digitacao(self):  # atas de 26/05 e 25/08/2026
        t = norm(
            "REQUERIMENTO Nº. 81/2026, DE AUTORIA DOA NOBRE VEREADOR CHICÃO DO DIRETO, SOLICITANDO X. O PRESIDENTE: OK. "
            "VERIFICAÇÃO DE PRESENÇA DOS SENHORES VEREADORES, ATRAVÉS DE CHAMADA, PARA O INÍCIO DA ORDEM DO DIA. "
            "O SECRETÁRIO: CÉSAR ADRIANI FARALI - MDB (AUSENTE). O PRESIDENTE: SÉTIMO ITEM DA ORDEM DO DIA "
            "O PROJETO FOI RETIRADO DA PAUTA A PEDIDO DO AUTOR.")
        a = ler_ata(t)
        self.assertEqual(a["requerimentos"], {"81/2026": "CHICAO DO DIRETO"})
        self.assertEqual(a["chamada"], [("CESAR ADRIANI FARALI", "AUSENTE")])
        self.assertEqual(a["itens_retirados_sem_nome"], 1)

    def test_ata_resumida(self):  # trechos de ata
        t = norm(
            "INDICAÇÕES: 486 A 488. AUTORIA: VEREADORA JOSI MOURA INDICA: A. INDICA: B. "
            "REQUERIMENTO Nº. 170/2026, DE AUTORIA DA NOBRE VEREADORA JOSI MOURA, SOLICITANDO X. O PRESIDENTE: OK. "
            "REQUERIMENTO Nº 171/2026, DE AUTORIA DA NOBRE VEREADORA JOSI MOURA SOLICITANDO Y. O PRESIDENTE: OK. "
            "REQUERIMENTO Nº 189/2026, DE AUTORIA DOS NOBRES VEREADORES SIGNATÁRIOS, SOLICITANDO Z. "
            "VERIFICAÇÃO DE PRESENÇA DOS SENHORES VEREADORES, ATRAVÉS DE CHAMADA, PARA O INÍCIO DA ORDEM DO DIA. "
            "A SECRETÁRIA: CÉSAR ADRIANI FARALI - MDB (PRESENTE); EZEQUIEL ALVES DE OLIVEIRA - PSD (AUSENTE). "
            "O PRESIDENTE: PRIMEIRO ITEM DA ORDEM DO DIA, PROJETO. SOLICITO ... ANUNCIAR SEUS VOTOS. "
            "A SECRETÁRIA: CÉSAR ADRIANI FARALI - MDB (APROVO). O PRESIDENTE: APROVADO.")
        a = ler_ata(t)
        self.assertEqual(a["indicacoes"], [("JOSI MOURA", [486, 487, 488])])
        self.assertEqual(a["requerimentos"], {"170/2026": "JOSI MOURA", "171/2026": "JOSI MOURA", "189/2026": None})
        self.assertEqual(a["chamada"], [("CESAR ADRIANI FARALI", "PRESENTE"), ("EZEQUIEL ALVES DE OLIVEIRA", "AUSENTE")])
        self.assertEqual((a["votacoes_nominais"], a["votos_dados_no_texto"], a["itens_ordem_do_dia"]), (1, 1, 1))
        self.assertEqual(a["votos"], [("CESAR ADRIANI FARALI", "APROVO")])


class TestRelatorio(unittest.TestCase):
    def test_status_automatico(self):
        r = Relatorio()
        r.add("x", "igual", 3, 3)
        r.add("x", "diferente", 3, 4)
        r.add("x", "sem fonte", 3, "-", PENDENTE)
        self.assertEqual([len(r.de(s)) for s in ("bate", DIVERGE, PENDENTE)], [1, 1, 1])


if __name__ == "__main__":
    unittest.main()
