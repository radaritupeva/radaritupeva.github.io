"""Testes da leitura própria da auditoria (auditoria/auditar_dados.py). Rodar com:
    C:\\Tools\\python-envs\\itupeva\\Scripts\\python.exe -m unittest discover -s tests -v

Os textos marcados como "ata" foram copiados das atas reais de 2026.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "auditoria"))

from auditar_dados import (BATE, DIVERGE, NOTA_PALAVRA, PENDENTE, Nomes, Relatorio, autores_da_ata,  # noqa: E402
                           conferir_com_palavras, contar_itens, entradas, ler_ata, norm, numeros_da_faixa)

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

    def test_parenteses_duplicados_na_chamada_e_no_voto(self):  # ata da sessão 253 (2025) e erro de digitação
        # na ata: "NOME - UNIÃO ((PRESENTE)", com o "(" repetido depois do partido
        self.assertEqual(entradas(norm("FULANO DE TAL - UNIÃO ((PRESENTE); CÉSAR ADRIANI FARALI - MDB (PRESENTE)")),
                         [("FULANO DE TAL", "PRESENTE"), ("CESAR ADRIANI FARALI", "PRESENTE")])
        a = ler_ata(norm(
            "VERIFICAÇÃO DE PRESENÇA DOS SENHORES VEREADORES, ATRAVÉS DE CHAMADA, PARA O INÍCIO DA ORDEM DO DIA. "
            "O SECRETÁRIO: EZEQUIEL ALVES DE OLIVEIRA - PSD ((PRESENTE); CÉSAR ADRIANI FARALI - MDB (PRESENTE). "
            "O PRESIDENTE: PRIMEIRO ITEM DA ORDEM DO DIA. SOLICITO ... ANUNCIAR SEUS VOTOS. "
            "A SECRETÁRIA: CÉSAR ADRIANI FARALI - MDB ((APROVO); EZEQUIEL ALVES DE OLIVEIRA - PSD (AUSENTE). "
            "O PRESIDENTE: APROVADO."))
        self.assertEqual(a["chamada"], [("EZEQUIEL ALVES DE OLIVEIRA", "PRESENTE"), ("CESAR ADRIANI FARALI", "PRESENTE")])
        self.assertEqual(a["votos"], [("CESAR ADRIANI FARALI", "APROVO"), ("EZEQUIEL ALVES DE OLIVEIRA", "AUSENTE")])
        self.assertEqual(a["votos_dados_no_texto"], 1)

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


class TestFormatosDe2025E2026(unittest.TestCase):
    """Formatos que a auditoria ainda não lia (atas de 2025 e 2026). Trechos reais, resumidos."""

    def test_presidente_mulher_na_chamada_e_nos_votos(self):  # ata 261 (presidida por mulher)
        t = norm(
            "A PRESIDENTE: SOLICITO A PRIMEIRA SECRETÁRIA QUE PROCEDA A VERIFICAÇÃO DE PRESENÇA DOS SENHORES "
            "VEREADORES, ATRAVÉS DE CHAMADA, PARA O INÍCIO DA ORDEM DO DIA. A SECRETÁRIA: CÉSAR ADRIANI FARALI - MDB "
            "(PRESENTE); EZEQUIEL ALVES DE OLIVEIRA - PSD (AUSENTE). A SECRETÁRIA: SENHOR PRESIDENTE, 01 (UM) VEREADOR "
            "PRESENTE. A PRESIDENTE: PRIMEIRO ITEM DA ORDEM DO DIA. SOLICITO ... ANUNCIAR SEUS VOTOS APENAS DIZENDO, "
            "APROVO, REJEITO OU ME ABSTENHO. A SECRETÁRIA: CÉSAR ADRIANI FARALI - MDB (APROVO); EZEQUIEL ALVES DE OLIVEIRA "
            "- PSD (AUSENTE). A PRESIDENTE: APROVADO POR UNANIMIDADE.")
        a = ler_ata(t)
        self.assertEqual(a["chamada"], [("CESAR ADRIANI FARALI", "PRESENTE"), ("EZEQUIEL ALVES DE OLIVEIRA", "AUSENTE")])
        self.assertEqual(a["votos"], [("CESAR ADRIANI FARALI", "APROVO"), ("EZEQUIEL ALVES DE OLIVEIRA", "AUSENTE")])
        self.assertEqual((a["votacoes_nominais"], a["votos_dados_no_texto"]), (1, 1))

    def test_chamada_sem_o_presidente_depois_da_lista(self):  # ata 251 (22/05/2025): depois da lista vem
        # "A SECRETÁRIA: SENHOR PRESIDENTE, 09 (NOVE) VEREADORES PRESENTES" e só então "A PRESIDENTE:"
        t = norm(
            "A PRESIDENTE: SOLICITO A PRIMEIRA SECRETÁRIA QUE PROCEDA A VERIFICAÇÃO DE PRESENÇA DOS SENHORES "
            "VEREADORES, ATRAVÉS DE CHAMADA, PARA O INÍCIO DA ORDEM DO DIA. A SECRETÁRIA: CÉSAR ADRIANI FARALI - MDB "
            "(PRESENTE); EZEQUIEL ALVES DE OLIVEIRA - PSD (AUSENTE); VINCENZO EPIFANIO JUNIOR - UNIÃO (PRESENTE). "
            "A SECRETÁRIA: SENHOR PRESIDENTE, 09 (NOVE) VEREADORES PRESENTES. A PRESIDENTE: PRIMEIRO AO NONO ITENS "
            "DA ORDEM DO DIA TURNO ÚNICO.")
        a = ler_ata(t)
        self.assertEqual(a["chamada"], [("CESAR ADRIANI FARALI", "PRESENTE"), ("EZEQUIEL ALVES DE OLIVEIRA", "AUSENTE"),
                                        ("VINCENZO EPIFANIO JUNIOR", "PRESENTE")])

    def test_lista_de_votos_sem_a_secretaria(self):  # ata 240 (18/02/2025): a lista começa logo após "ME ABSTENHO."
        t = norm(
            "O PRESIDENTE: SOLICITO À SENHORA PRIMEIRA SECRETÁRIA QUE DECLINE OS NOMES DOS SENHORES VEREADORES, "
            "QUE DEVERÃO ANUNCIAR SEUS VOTOS APENAS DIZENDO APROVO O VETO, REJEITO O VETO OU ME ABSTENHO. "
            "CÉSAR ADRIANI FARALI - MDB (APROVO); EDUARDO RODRIGO CUSTÓDIO - PL (REJEITO); EZEQUIEL ALVES DE OLIVEIRA "
            "- PSD (REJEITO); OSVANDO FERREIRA DOS SANTOS - MDB (APROVO) E VINCENZO EPIFANIO JUNIOR - UNIÃO (APROVO). "
            "O PRESIDENTE: REJEITADO O VETO POR 8 VOTOS.")
        a = ler_ata(t)
        self.assertEqual(a["votos"], [("CESAR ADRIANI FARALI", "APROVO"), ("EDUARDO RODRIGO CUSTODIO", "REJEITO"),
                                      ("EZEQUIEL ALVES DE OLIVEIRA", "REJEITO"),
                                      ("OSVANDO FERREIRA DOS SANTOS", "APROVO"),
                                      ("VINCENZO EPIFANIO JUNIOR", "APROVO")])

    def test_entradas_sem_ponto_e_virgula(self):  # atas 253, 255 e 262 (2025)
        lista = norm("MARCO ANTONIO MARCHI - PSD (APROVO) CÉSAR ADRIANI FARALI - MDB (APROVO); "
                     "EDUARDO RODRIGO CUSTÓDIO - PL (AUSENTE)")
        self.assertEqual(entradas(lista), [("MARCO ANTONIO MARCHI", "APROVO"), ("CESAR ADRIANI FARALI", "APROVO"),
                                           ("EDUARDO RODRIGO CUSTODIO", "AUSENTE")])

    def test_cabecalho_do_pdf_no_meio_do_nome(self):  # ata 243 (27/02/2025)
        lista = norm("CÉSAR ADRIANI FARALI - MDB (APROVO); EZEQUIEL ALVES - Itupeva -SP DE OLIVEIRA - PSD (APROVO); "
                     "FRANCISCO RODRIGO DA COSTA - MDB (AUSENTE)")
        self.assertEqual(entradas(lista), [("CESAR ADRIANI FARALI", "APROVO"),
                                           ("EZEQUIEL ALVES DE OLIVEIRA", "APROVO"),
                                           ("FRANCISCO RODRIGO DA COSTA", "AUSENTE")])
        self.assertEqual(autores_da_ata("PRIMO DO HORTÊNSIA - Itupeva -SP"), ["PRIMO DO HORTENSIA"])

    def test_indicacao_com_mindica_colado_ao_autor(self):  # ata 254 (2025)
        t = norm("INDICAÇÕES: 285 A 287. AUTORIA: VEREADOR PRIMO DO HORTÊNSIA MINDICA: REALIZAÇÃO DE ESTUDOS PARA "
                 "IMPLANTAÇÃO DE ROTATÓRIA NA AVENIDA NELSON GULA. INDICA: SUBSTITUIÇÃO DE LÂMPADA QUEIMADA. "
                 "INDICA: VISTORIA TÉCNICA NO CÓRREGO. INDICAÇÕES: 267 A 269. AUTORIA: VEREADOR JOEL MARANHÃO "
                 "INDICA: ELABORAÇÃO DE PROJETO DE LEI.")
        a = ler_ata(t)
        self.assertEqual(a["indicacoes"], [("PRIMO DO HORTENSIA", [285, 286, 287]), ("JOEL MARANHAO", [267, 268, 269])])

    def test_cabecalho_no_autor_de_indicacao_e_de_requerimento(self):  # ata 244 (2025): "- Itupeva -SP" no autor
        t = norm("INDICAÇÕES: 300 A 301. AUTORIA: VEREADOR PRIMO DO HORTÊNSIA - Itupeva -SP INDICA: ASFALTO. "
                 "INDICA: ILUMINAÇÃO. REQUERIMENTO Nº. 200/2025, DE AUTORIA DO NOBRE VEREADOR PRIMO DO HORTÊNSIA - "
                 "Itupeva -SP, SOLICITANDO INFORMAÇÕES. O PRESIDENTE: OK.")
        a = ler_ata(t)
        self.assertEqual(a["indicacoes"], [("PRIMO DO HORTENSIA", [300, 301])])
        self.assertEqual(autores_da_ata(a["requerimentos"]["200/2025"]), ["PRIMO DO HORTENSIA"])

    def test_itens_da_ordem_do_dia_so_os_anunciados_pelo_presidente(self):  # ata 252 (03/06/2025)
        t = norm("O PRESIDENTE: PRIMEIRO ITEM DA ORDEM DO DIA TURNO ÚNICO. APROVADO. "
                 "O VEREADOR OSVANDO FERREIRA DOS SANTOS, EM QUESTÃO DE ORDEM, PEDIU PARA SER RETIRADO O QUARTO ITEM "
                 "DA ORDEM DO DIA. O PRESIDENTE: QUARTO ITEM DA ORDEM DO DIA TURNO ÚNICO. "
                 "A PRESIDENTE: QUINTO ITEM DA ORDEM DO DIA TURNO ÚNICO.")
        self.assertEqual(ler_ata(t)["itens_ordem_do_dia"], 3)
        # ata 240 (18/02/2025): item único anunciado como "ÚNICO ITEM"
        self.assertEqual(ler_ata(norm("O PRESIDENTE: ÚNICO ITEM DA ORDEM DO DIA TURNO ÚNICO DE DISCUSSÃO."))
                         ["itens_ordem_do_dia"], 1)
        # ordinais compostos, femininos e grafias da ata 277 (19/12/2025), 285, 297 (22/09/2026) e 298, 301
        t = norm("O PRESIDENTE: DÉCIMO TERCEIRO ITEM DA ORDEM DO DIA TURNO ÚNICO. O PRESIDENTE: VIGÉSIMO NONO ITEM "
                 "DA ORDEM DO DIA TURNO ÚNICO. O PRESIDENTE: DÉCIMA ITEM DA ORDEM DO DIA. O PRESIDENTE: TECEIRO ITEM "
                 "DA ORDEM DO DIA. O PRESIDENTE: PRIMEIRO E ÚNICO ITEM DA ORDEM DO DIA. O PRESIDENTE: DÉCIMO SEGUNDO "
                 "ITEM DA ORDEM DO DIA, TURNO ÚNICO.")
        self.assertEqual(ler_ata(t)["itens_ordem_do_dia"], 6)
        # item retirado da pauta sem o nome do projeto (ata 291, 25/08/2026)
        self.assertEqual(ler_ata(norm("O PRESIDENTE: SÉTIMO ITEM DA ORDEM DO DIA O PROJETO FOI RETIRADO DA PAUTA."))
                         ["itens_retirados_sem_nome"], 1)


class TestNomeDeUmaPalavra(unittest.TestCase):
    """'VEREADOR PRIMO', 'VEREADOR CHICÃO': nome de uma palavra só vai para pendentes, nunca para 'bate'."""

    def setUp(self):
        self.n = Nomes(VEREADORES)

    def test_palavra_do_nome_parlamentar_liga_com_pendencia(self):  # ata (requerimentos de 2025 e 2026)
        self.assertEqual(self.n.cod("PRIMO"), 1)
        self.assertEqual(self.n.aproximados["PRIMO"], (1, NOTA_PALAVRA))
        self.assertEqual(self.n.cod("CHICAO"), 3)
        self.assertEqual(self.n.sem_vinculo, {})

    def test_nome_exato_de_uma_palavra_nao_e_aproximacao(self):
        self.assertEqual(self.n.cod("JUBA"), 5)
        self.assertFalse(self.n.palavra_solta("JUBA"))
        self.assertEqual(self.n.aproximados, {})

    def test_palavra_compartilhada_por_dois_vereadores_nao_liga(self):
        n = Nomes([{"cod": 1, "nome": "Josi Moura", "nome_completo": "A"},
                   {"cod": 2, "nome": "Josi Silva", "nome_completo": "B"}])
        self.assertIsNone(n.cod("JOSI"))
        self.assertIn("JOSI", n.sem_vinculo)

    def test_requerimento_de_nome_de_uma_palavra_na_ata(self):  # trecho da ata 302 (17/11/2026), com nome trocado
        a = ler_ata(norm("A SECRETARIA: REQUERIMENTO NO. 150/2026, DE AUTORIA DO NOBRE VEREADOR PRIMO, "
                         "SOLICITANDO AO SENHOR PREFEITO INFORMACOES SOBRE A PRAÇA. O PRESIDENTE: OK."))
        self.assertEqual(a["requerimentos"], {"150/2026": "PRIMO"})
        self.assertEqual(self.n.cod(a["requerimentos"]["150/2026"]), 1)
        self.assertTrue(self.n.palavra_solta("PRIMO"))

    def test_contagem_com_palavra_fica_pendente(self):
        # robô 9, portal 7 sem o nome de uma palavra e 9 com ele: diferença explicada, pendente
        self.assertEqual(conferir_com_palavras(9, 9, 2, "Primo do Hortênsia")[0], PENDENTE)
        self.assertEqual(conferir_com_palavras(7, 9, 2, "Primo do Hortênsia")[0], PENDENTE)
        self.assertEqual(conferir_com_palavras(8, 9, 2, "Primo do Hortênsia")[0], DIVERGE)
        self.assertEqual(conferir_com_palavras(34, 34, 0, "Chicão do Direto"), (BATE, ""))
        status, obs = conferir_com_palavras(9, 9, 2, "Primo do Hortênsia")
        self.assertIn("2 caso(s) de nome de uma palavra", obs)


class TestItensDaOrdemDoDia(unittest.TestCase):
    def test_faixa_votada_em_conjunto_conta_cada_item(self):  # ata 258 (12/08/2025)
        t = norm("O PRESIDENTE: PRIMEIRO AO TERCEIRO ITEM DA ORDEM DO DIA TURNO ÚNICO DE DISCUSSÃO E VOTAÇÃO, "
                 "ENGLOBADAMENTE, NOS TERMOS DO ART. 210 DO REGIMENTO INTERNO, AOS SEGUINTES PROJETOS DE LEI. "
                 "- PROJETO DE LEI Nº 1.808, DE AUTORIA DO EXECUTIVO. "
                 "O PRESIDENTE: QUARTO ITEM DA ORDEM DO DIA ÚNICO TURNO DE DISCUSSÃO E VOTAÇÃO AO PROJETO DE LEI "
                 "Nº 1.206, DE AUTORIA DOS VEREADORES MARCO ANTONIO MARCHI E VINCENZO JUBA.")
        self.assertEqual(ler_ata(t)["itens_ordem_do_dia"], 4)
        self.assertEqual(contar_itens(t)["total"], 4)

    def test_faixa_so_com_o_ordinal_inicial_e_final(self):  # ata 258: faixa sozinha
        self.assertEqual(ler_ata(norm("O PRESIDENTE: PRIMEIRO AO TERCEIRO ITEM DA ORDEM DO DIA TURNO ÚNICO."))
                         ["itens_ordem_do_dia"], 3)

    def test_faixa_com_plural_itens(self):  # ata 251 (22/05/2025): "PRIMEIRO AO NONO ITENS"
        self.assertEqual(ler_ata(norm("A PRESIDENTE: PRIMEIRO AO NONO ITENS DA ORDEM DO DIA TURNO ÚNICO DE "
                                      "DISCUSSÃO E VOTAÇÃO, ENGLOBADAMENTE NOS TERMOS DO ART. 210."))
                         ["itens_ordem_do_dia"], 9)

    def test_item_sem_numero_conta_um_e_nao_dobra(self):  # ata 247 (16/04/2025), trechos resumidos
        t = norm(
            "O PRESIDENTE: SEGUNDO ITEM DA ORDEM DO DIA TURNO ÚNICO DE DISCUSSÃO E VOTAÇÃO AO PROJETO DE EMENDA "
            "MODIFICATIVA Nº 01, DE AUTORIA DA MESA DIRETORA, QUE ALTERA DISPOSITIVO NO PROJETO DE LEI COMPLEMENTAR "
            "Nº 658. O PRESIDENTE: EM DISCUSSÃO, CONTINUA EM DISCUSSÃO, EM VOTAÇÃO. "
            "O PRESIDENTE: TERCEIRO ITEM DA ORDEM DO DIA TURNO ÚNICO DE DISCUSSÃO E VOTAÇÃO, COM REDAÇÃO FINAL, AO "
            "PROJETO DE LEI COMPLEMENTAR Nº 658, DE AUTORIA DO EXECUTIVO. "
            "O PRESIDENTE: APROVADO POR UNANIMIDADE DE 11 (ONZE) VOTOS. "
            "O PRESIDENTE: QUARTO ITEM DA ORDEM DO DIA TURNO ÚNICO DE DISCUSSÃO E VOTAÇÃO AO PROJETO DE LEI "
            "COMPLEMENTAR DA CÂMARA Nº 18, DE AUTORIA DA MESA DIRETORA. "
            "O PRESIDENTE: TURNO ÚNICO DE DISCUSSÃO E VOTAÇÃO AO PROJETO DE EMENDA SUPRESSIVA Nº 01, DE AUTORIA DA "
            "MESA DIRETORA, QUE SUPRIME DISPOSITIVOS DO PROJETO DE LEI COMPLEMENTAR Nº 658. "
            "O PRESIDENTE: EM DISCUSSÃO, CONTINUA EM DISCUSSÃO, EM VOTAÇÃO.")
        # 2º, 3º e 4º com ordinal, mais o item sem número: 4 (o "TURNO ÚNICO" dos itens com ordinal não conta de novo)
        self.assertEqual(ler_ata(t)["itens_ordem_do_dia"], 4)

    def test_eleicao_da_mesa_na_posse_nao_conta(self):  # ata 241 (01/01/2025), resumida
        t = norm("O PRESIDENTE: ÚNICO ITEM DA ORDEM DO DIA, ELEIÇÃO DA MESA DIRETORA DA CÂMARA MUNICIPAL DE ITUPEVA, "
                 "ESTADO DE SÃO PAULO, PARA O BIÊNIO 2025/2026. O PRESIDENTE: CONFORME DISPÕE O REGIMENTO, A MESA "
                 "DIRETORA TEM MANDATO DE DOIS ANOS.")
        a = ler_ata(t)
        self.assertEqual((a["itens_ordem_do_dia"], a["itens_eleicao_mesa"]), (0, 1))


class TestRelatorio(unittest.TestCase):
    def test_status_automatico(self):
        r = Relatorio()
        r.add("x", "igual", 3, 3)
        r.add("x", "diferente", 3, 4)
        r.add("x", "sem fonte", 3, "-", PENDENTE)
        self.assertEqual([len(r.de(s)) for s in ("bate", DIVERGE, PENDENTE)], [1, 1, 1])


if __name__ == "__main__":
    unittest.main()
