"""Decisões do dono do projeto sobre atas de 2025 (trechos reais das atas, resumidos). Rodar com:
    C:\\Tools\\python-envs\\itupeva\\Scripts\\python.exe -m unittest discover -s tests -v

1. Nome de uma palavra só (ex.: "VEREADOR PRIMO") liga só pela primeira palavra de um apelido.
2. Faixa de itens votados em conjunto ("PRIMEIRO AO TERCEIRO ITEM", ata 258, 12/08/2025).
3. Eleição da Mesa Diretora (ata 241, 01/01/2025) fica fora das matérias.
"""
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scraper"))

from materias import e_eleicao_da_mesa  # noqa: E402
from poc_vereador import Parlamentar, analisar_ata, casa_nome  # noqa: E402

# Nomes reais dos vereadores (lista do SAPL, em cache).
PRIMO = Parlamentar(cod=10, nome="Primo do Hortênsia", partido="", ativo=True,
                    nome_completo="Everaldo Moreira de Freitas")
CHICAO = Parlamentar(cod=31, nome="Chicão do Direto", partido="", ativo=True,
                     nome_completo="Francisco Rodrigues da Costa")
DUZINHO = Parlamentar(cod=23, nome="Duzinho", partido="", ativo=True,
                      nome_completo="Eduardo Rodrigo Custódio")
EZEQUIEL = Parlamentar(cod=6, nome="Ezequiel Alves de Oliveira", partido="", ativo=True,
                       nome_completo="Ezequiel Alves de Oliveira")
MARCIO = Parlamentar(cod=9, nome="Marcio Gallo", partido="", ativo=True,
                     nome_completo="Marcio Alves dos Santos")


class TestNomeDeUmaPalavra(unittest.TestCase):
    def test_primo_liga_pelo_apelido(self):  # ata de 2025/2026: "VEREADOR PRIMO" como autor de requerimento
        self.assertTrue(casa_nome("VEREADOR PRIMO", PRIMO))
        self.assertTrue(casa_nome("PRIMO", PRIMO))

    def test_chicao_liga_pelo_apelido(self):  # ata de 2025/2026: "VEREADOR CHICÃO" como autor de requerimento
        self.assertTrue(casa_nome("VEREADOR CHICÃO", CHICAO))

    def test_parte_do_meio_do_nome_nao_liga(self):
        # "HORTÊNSIA" está dentro do apelido, mas não é a primeira palavra: antes ligava por substring
        self.assertFalse(casa_nome("HORTÊNSIA", PRIMO))
        # "RODRIGO" está no meio do nome civil de Duzinho ("EDUARDO RODRIGO CUSTÓDIO")
        self.assertFalse(casa_nome("RODRIGO", DUZINHO))
        # "ALVES" está no meio do nome do Ezequiel
        self.assertFalse(casa_nome("ALVES", EZEQUIEL))

    def test_uma_palavra_nao_liga_a_outro_vereador(self):
        self.assertFalse(casa_nome("PRIMO", CHICAO))
        self.assertFalse(casa_nome("CHICÃO", PRIMO))

    def test_dois_nomes_seguem_a_regra_atual(self):
        # ligação por substring do apelido completo, como antes
        self.assertTrue(casa_nome("PRIMO DO HORTÊNSIA", PRIMO))
        self.assertTrue(casa_nome("MARCIO GALLO", MARCIO))
        # nome civil em ordem (nome e sobrenome, sem o do meio): regra de 2+ palavras, como antes
        self.assertTrue(casa_nome("EDUARDO CUSTODIO", DUZINHO))
        self.assertFalse(casa_nome("EDUARDO CUSTODIO", CHICAO))


# Ata 258 (12/08/2025), trecho real. Os três primeiros projetos foram votados englobadamente.
FAIXA_258 = (
    "O PRESIDENTE: PRIMEIRO AO TERCEIRO ITEM DA ORDEM DO DIA TURNO ÚNICO DE DISCUSSÃO E VOTAÇÃO, ENGLOBADAMENTE, "
    "NOS TERMOS DO ART. 210 DO REGIMENTO INTERNO, AOS SEGUINTES PROJETOS DE LEI. "
    "- PROJETO DE LEI Nº 1.808, DE AUTORIA DO EXECUTIVO, QUE DENOMINA A TRAVESSA 08 (OITO) DO BAIRRO "
    "PARQUE DOS CAFEZAIS I, NESTE MUNICÍPIO DE ITUPEVA, ESTADO DE SÃO PAULO, DE RUA ERNESTO DE ALMEIDA. "
    "- PROJETO DE LEI Nº 1.809, DE AUTORIA DO EXECUTIVO, QUE DENOMINA A TRAVESSA 07 (SETE) DO BAIRRO "
    "PARQUE DOS CAFEZAIS I, NESTE MUNICÍPIO DE ITUPEVA, ESTADO DE SÃO PAULO, DE RUA THEODOMIRO TONOLI. "
    "- PROJETO DE LEI Nº 1.198, DE AUTORIA DA VEREADORA JOSI MOURA, QUE DENOMINA A ÀREA INSTITUCIONAL E A ÀREA "
    "DO SISTEMA DE LAZER 2 (DOIS), DO BAIRRO SANTA HELENA, MUNICÍPIO DE ITUPEVA, ESTADO DE SÃO PAULO, DE PARQUE "
    "MUNICIPAL GAEL ANDREW ALVES. "
    "O PRESIDENTE: EM DISCUSSÃO, COM A PALVRA A VEREADORA JOSI MOURA, SUA FALA ESTA GRAVADA NESTA CASA DE LEIS. "
    "O PRESIDENTE: EM VOTAÇÃO OS SENHORES QUE APORVAM PERMANEÇAM COMO SE ENCONTRAM APROVADO POR UNANIMIDADE DE "
    "12 (DOZE) VOTOS. "
    "O PRESIDENTE: QUARTO ITEM DA ORDEM DO DIA ÚNICO TURNO DE DISCUSSÃO E VOTAÇÃO AO PROJETO DE LEI Nº 1.206, "
    "DE AUTORIA DOS VEREADORES MARCO ANTONIO MARCHI E VINCENZO JUBA, QUE DISPÕE SOBRE A EMISSÃO DE RUÍDOS SONOROS "
    "EXCESSIVOS PROVENIENTES DE ESCAPAMENTOS DE MOTOCICLETAS, VEÍCULOS AUTOMOTORES E SIMILIARES, E DÁ OUTRAS "
    "PROVIDÊNCIAS. O PRESIDENTE: EM DISCUSSÃO."
)


class TestFaixaEnglobada(unittest.TestCase):
    def test_cada_projeto_vira_um_item_com_o_resultado_da_faixa(self):
        itens = analisar_ata(FAIXA_258)["ordem_do_dia"]
        self.assertEqual([i["ordem"] for i in itens], ["PRIMEIRO", "SEGUNDO", "TERCEIRO", "QUARTO"])
        self.assertEqual([i["posicao"] for i in itens], [1, 2, 3, 4])  # a posição segue a ordem da ata
        self.assertEqual([i.get("englobada") for i in itens], [True, True, True, None])
        self.assertTrue(itens[0]["descricao"].startswith("PROJETO DE LEI Nº 1.808"))
        self.assertTrue(itens[1]["descricao"].startswith("PROJETO DE LEI Nº 1.809"))
        self.assertTrue(itens[2]["descricao"].startswith("PROJETO DE LEI Nº 1.198"))
        self.assertTrue(itens[2]["descricao"].endswith("GAEL ANDREW ALVES"))
        for i in itens[:3]:
            self.assertEqual(i["resultado"], "APROVADO POR UNANIMIDADE DE 12 (DOZE) VOTOS")
        self.assertNotIn("englobada", itens[3])  # o quarto item não faz parte da faixa
        self.assertEqual(analisar_ata(FAIXA_258)["alertas"], [])

    def test_votos_da_faixa_ficam_so_no_primeiro_item(self):
        # Variante da ata 258 com votação nominal (a ata real foi simbólica): o voto não pode contar três vezes.
        t = FAIXA_258.replace(
            "COMO SE ENCONTRAM APROVADO POR UNANIMIDADE DE 12 (DOZE) VOTOS.",
            "COMO SE ENCONTRAM. SOLICITO À SENHORA SECRETÁRIA QUE DECLINE OS NOMES DOS SENHORES VEREADORES, QUE "
            "DEVERÃO ANUNCIAR SEUS VOTOS. A SECRETÁRIA: CÉSAR ADRIANI FARALI - MDB (APROVO); JOSÉ CIRINEU FILHO - PL "
            "(APROVO). O PRESIDENTE: APROVADO POR UNANIMIDADE DE 12 (DOZE) VOTOS.", 1)
        itens = analisar_ata(t)["ordem_do_dia"]
        self.assertEqual(len(itens), 4)
        self.assertEqual([(v["nome_na_ata"], v["voto"]) for v in itens[0]["votacao_nominal"]],
                         [("CÉSAR ADRIANI FARALI", "APROVO"), ("JOSÉ CIRINEU FILHO", "APROVO")])
        self.assertEqual(itens[1]["votacao_nominal"], [])
        self.assertEqual(itens[2]["votacao_nominal"], [])
        self.assertEqual(itens[1]["resultado"], itens[0]["resultado"])

    def test_contagem_que_nao_bate_gera_alerta_e_nenhum_item(self):
        # "PRIMEIRO AO QUARTO" anuncia 4 itens, mas a ata lista 3 projetos.
        t = FAIXA_258.replace("PRIMEIRO AO TERCEIRO ITEM", "PRIMEIRO AO QUARTO ITEM", 1)
        r = analisar_ata(t)
        self.assertEqual([i["ordem"] for i in r["ordem_do_dia"]], ["QUARTO"])  # só o item que a ata numera
        self.assertFalse(any("englobada" in i for i in r["ordem_do_dia"]))
        self.assertEqual(len(r["alertas"]), 1)
        self.assertTrue(r["alertas"][0].startswith(
            "itens de primeiro a quarto votados em conjunto, 3 projetos encontrados"), r["alertas"][0])


# Ata 251 (22/05/2025), trecho real resumido: a faixa vem no plural ("PRIMEIRO AO NONO ITENS"), sem traços entre
# os projetos, e a lista termina na votação englobada ("A PRESIDENTE: EM VOTAÇÃO ENGLOBADA").
FAIXA_251 = """A PRESIDENTE: PRIMEIRO AO NONO ITENS DA ORDEM DO DIA TURNO ÚNICO DE DISCUSSÃO E VOTAÇÃO, ENGLOBADAMENTE NOS TERMOS DO ART. 210 DO REGIMENTO INTERNO, AOS SEGUINTES PROJETOS DE LEI. PROJETO DE LEI Nº 1.802, DE AUTORIA DO EXECUTIVO, QUE DENOMINA A ÁREA DE LAZER LOCALIZADA NO BAIRRO JARDIM ALEGRIA, NESTE MUNICÍPIO DE ITUPEVA, ESTADO DE SÃO PAULO, DE ´´ÁREA DE LAZER ALAN DE JESUS OLIVEIRA`` E DÁ OUTRAS PROVIDÊNCIAS. A PRESIDENTE: VEREADOR CÉSAR FARALI FEZ O USO DA PALAVRA DO PROJETO DE LEI Nº 1.802, SUA FALA ESTA GRAVADA NESTA CASA DE LEIS. A PRESIDENTE: PROJETO DE LEI Nº 1.803, DE AUTORIA DO EXECUTIVO, QUE DENOMINA O CENTRO DE ESPECIALIDADES E DIAGNÓSTICOS, NESTE MUNICÍPIO DE ITUPEVA, ESTADO DE SÃO PAULO, DE ´´CENTRO DE ESPECIALIDADES E DIAGNÓSTICOS MIRIAN CRISTIANE SEVERINO``. A PRESIDENTE: VEREADOR CÉSAR FARALI FEZ O USO DA PALAVRA DO PROJETO DE LEI Nº 1.803, SUA FALA ESTA GRAVADA NESTA CASA DE LEIS. A PRESIDENTE: PROJETO DE LEI Nº 1.804, DE AUTORIA DO EXECUTIVO, QUE DENOMINA O CENTRO DE ATENDIMENTO EDUCACIONAL ESPECIALIZADO, NESTE MUNICÍPIO DE ITUPEVA, ESTADO DE SÃO PAULO, DE ´´CENTRO DE ATENDIMENTO ESPECIALIZADO MARIA ELIZA ORLANDI``. A PRESIDENTE: COM A PALAVRA O VEREADOR CÉSAR FARALI, SUA FALA ESTA GRAVADA NESTA CASA DE LEIS. A PRESIDENTE: PROJETO DE Nº 1.110, DE AUTORIA DO NOBRE VEREADOR DUZINHO, QUE DENOMINA A PRAÇA LOCALIZADA NO BAIRRO VILA INDEPENDÊNCIA, MUNICÍPIO DE ITUPEVA, ESTADO DE SÃO PAULO, DE PRAÇA OLAVO DE CARVALHO. A PRESIDENTE: O AUTOR DO PROJETO ESTÁ AUSENTE DA SESSÃO EXTRAORDINÁRIA. A PRESIDENTE: PROJETO DE LEI Nº 1.155, DE AUTORIA DO NOBRE VEREADOR CÉSAR FARALI, QUE DENOMINA VIA DE ACESSO 01 (UM), LOCALIZADO NO BAIRRO VILA ESPERANÇA, MUNICÍPIO DE ITUPEVA, ESTADO DE SÃO PAULO, VIA DE ACESSO JOSÉ WILSON DA SILVA. A PRESIDENTE: COM A PALAVRA O AUTOR DO PROJETO VEREADOR CÉSAR FARALI, SUA FALA ESTA GRAVADA NESTA CASA DE LEIS. A PRESIDENTE: PROJETO DE LEI Nº 1.156, DE AUTORIA DO NOBRE VEREADOR CÉSAR FARALI, QUE DENOMINA A VIA DE ACESSO 01 (UM), LOCALIZADA NO BAIRRO VILA SÃO MIGUEL, MUNICÍPIO DE ITUPEVA ESTADO DE SÃO PAULO, DE VIA DE ACESSO DORIVAL APARECIDO SOARES. A PRESIDENTE: COM A PALAVRA O AUTOR DO PROJETO VEREADOR CÉSAR FARALI, SUA FALA ESTA GRAVADA NESTA CASA DE LEIS. A PRESIDENTE: PROJETO DE LEI Nº 1.157, DE AUTORIA DA NOBRE VEREADORA JOSI MOURA, QUE DENOMINA A RUA 1 (UM) DO BAIRRO PAU D´OLEO II, MUNICÍPIO DE ITUPEVA, ESTADO DE SÃO PAULO, DE RUA JANNY RODRIGUES DE SOUZA BELISÁRIO. A PRESIDENTE: COM A PALAVRA A AUTORA DO PROJETO VEREADORA JOSI MOURA, SUA FALA ESTA GRAVADA NESTA CASA DE LEIS. A PRESIDENTE: PROJETO DE LEI Nº 1.158, DE AUTORIA DA NOBRE VEREADORA JOSI MOURA, QUE DENOMINA A RUA 1 (UM) DO BAIRRO BELA VISTA, MUNICÍPIO DE ITUPEVA, ESTADO DE SÃO PAULO, DE RUA ANDREA MENDES. A PRESIDENTE: COM A PALAVRA A AUTORA DO PROJETO VEREADORA JOSI MOURA, SUA FALA ESTA GRAVADA NESTA CASA DE LEIS. A PRESIDENTE: PROJETO DE LEI Nº 1.162, DE AUTORIA DA NOBRE VEREADORA JOSI MOURA, QUE DENOMINA A RUA 4 (QUATRO) DO BAIRRO BELA VISTA, MUNICÍPIO DE ITUPEVA, ESTADO DE SÃO PAULO, DE RUA MARIA CONCEIÇÃO DOS SANTOS. A PRESIDENTE: COM A PALAVRA A AUTORA DO PROJETO VEREADORA JOSI MOURA E CONCEDEU A PARTE A VEREADORA JU ALBUQUERQUE, SUAS FALAS ESTÃO GRAVADAS NESTA CASA DE LEIS. A PRESIDENTE: EM VOTAÇÃO ENGLOBADA OS PROJETOS DE LEI., OS SENHORES VEREADORES QUE APROVAM PERMANEÇAM COMO SE ENCONTRAM, APROVADO POR UNANIMIDADE DE 08 (OITO) VOTOS. A PRESIDENTE: ENCERRADA A ORDEM DO DIA SOLICITO À SENHORA SECRETÁRIA QUE PROCEDA A VERIFICAÇÃO DE PRESENÇA DOS SENHORES VEREADORES, ATRAVÉS DE CHAMADA."""


class TestFaixaNoPlural(unittest.TestCase):
    def test_nove_projetos_viram_nove_itens(self):
        r = analisar_ata(FAIXA_251)
        itens = r["ordem_do_dia"]
        self.assertEqual([i["ordem"] for i in itens],
                         ["PRIMEIRO", "SEGUNDO", "TERCEIRO", "QUARTO", "QUINTO", "SEXTO", "SÉTIMO", "OITAVO", "NONO"])
        self.assertTrue(all(i.get("englobada") is True for i in itens))
        self.assertTrue(itens[0]["descricao"].startswith("PROJETO DE LEI Nº 1.802"))
        self.assertTrue(itens[3]["descricao"].startswith("PROJETO DE Nº 1.110"))  # a ata escreve "DE Nº"
        self.assertTrue(itens[8]["descricao"].startswith("PROJETO DE LEI Nº 1.162"))
        # o texto da fala ("VEREADOR CÉSAR FARALI FEZ O USO DA PALAVRA DO PROJETO...") não vira projeto nem item
        self.assertFalse(any("FEZ O USO DA PALAVRA" in i["descricao"] for i in itens))
        self.assertTrue(all(i["resultado"] == "APROVADO POR UNANIMIDADE DE 08 (OITO) VOTOS" for i in itens))
        self.assertEqual(r["alertas"], [])

    def test_contagem_que_nao_bate_no_plural_gera_alerta(self):
        # "PRIMEIRO AO DÉCIMO ITENS" anuncia 10, a ata lista 9 projetos: nenhum item, um alerta
        t = FAIXA_251.replace("PRIMEIRO AO NONO ITENS", "PRIMEIRO AO DÉCIMO ITENS", 1)
        r = analisar_ata(t)
        self.assertEqual(r["ordem_do_dia"], [])
        self.assertEqual(len(r["alertas"]), 1)
        self.assertTrue(r["alertas"][0].startswith(
            "itens de primeiro a décimo votados em conjunto, 9 projetos encontrados"), r["alertas"][0])


# Ata 241 (01/01/2025), trecho real: eleição da Mesa Diretora como único item da Ordem do Dia.
MESA_241 = (
    "O PRESIDENTE: ÚNICO ITEM DA ORDEM DO DIA, ELEIÇÃO DA MESA DIRETORA DA CÂMARA MUNICIPAL DE ITUPEVA, "
    "ESTADO DE SÃO PAULO, PARA O BIÊNIO 2025/2026. O PRESIDENTE: CONFORME DISPOSIÇÃO LEGAL, A MESA DIRETORA DA "
    "CÂMARA MUNICIPAL DE ITUPEVA, ESTADO DE SÃO PAULO, TEM O MANDATO DE DOIS ANOS E É COMPOSTA PELO PRESIDENTE, "
    "1º E DO 2º SECRETÁRIOS. O PRESIDENTE: CONFORME DISPÕE NOSSO REGIMENTO INTERNO, A ELEIÇÃO SE FARÁ CARGO A "
    "CARGO, ATRAVÉS DE VOTO PÚBLICO E NOMINAL."
)


class TestEleicaoDaMesa(unittest.TestCase):
    def test_eleicao_da_mesa_nao_e_materia(self):
        itens = analisar_ata(MESA_241)["ordem_do_dia"]
        self.assertEqual(len(itens), 1)
        self.assertTrue(itens[0]["descricao"].startswith("ELEIÇÃO DA MESA DIRETORA"))
        self.assertTrue(e_eleicao_da_mesa(itens[0]["descricao"]))

    def test_outros_itens_continuam_sendo_materia(self):
        self.assertFalse(e_eleicao_da_mesa(
            "PRIMEIRO TURNO DE DISCUSSÃO E VOTAÇÃO AO PROJETO DE LEI Nº 1.206, DE AUTORIA DOS VEREADORES "
            "MARCO ANTONIO MARCHI E VINCENZO JUBA"))
        self.assertFalse(e_eleicao_da_mesa(FAIXA_258[:200]))




class TestErrosDeDigitacao(unittest.TestCase):
    def test_presidnete_encerra_o_texto_do_item(self):
        # ata 258 (12/08/2025): "O PRESIDNETE:" com letras trocadas
        t = ("O PRESIDENTE: QUINTO ITEM DA ORDEM DO DIA TURNO ÚNICO DE DISCUSSÃO E VOTAÇÃO AO PROJETO DE MOÇÃO Nº 401, "
             "DE AUTORIA DA VEREADORA JOSI MOURA, DE CONGRATULAÇÕES, A GUARDA CIVIL MUNICIPAL DE ITUPEVA. "
             "O PRESIDNETE: COM A PALAVRA A AUTORA DO PROJETO DE MOÇÃO A VEREADORA JOSI MOURA. "
             "O PRESIDENTE: EM VOTAÇÃO, APROVADO POR UNANIMIDADE DE 12 (DOZE) VOTOS.")
        item = analisar_ata(t)["ordem_do_dia"][0]
        self.assertNotIn("COM A PALAVRA", item["descricao"])
        self.assertTrue(item["descricao"].endswith("GUARDA CIVIL MUNICIPAL DE ITUPEVA"))


class TestNomeVazio(unittest.TestCase):
    def test_nome_vazio_nao_liga(self):
        self.assertFalse(casa_nome("", PRIMO))
        self.assertFalse(casa_nome("VEREADOR ", PRIMO))


if __name__ == "__main__":
    unittest.main()
