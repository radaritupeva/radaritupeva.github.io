"""Testes da classificação. Rodar com:
    C:\\Tools\\python-envs\\itupeva\\Scripts\\python.exe -m unittest discover -s tests -v

Os casos marcados como "ata" foram copiados das atas reais de 2026. Os marcados como
"exemplo" cobrem regras que ainda não apareceram na amostra.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scraper"))

from classificacao import GRUPOS, REGRAS, TIPOS, classificar, tipo_da_materia  # noqa: E402
from materias import chave, materia_do_item, separar_autor_adentrado, separar_coautores  # noqa: E402


class TestClassificar(unittest.TestCase):
    def caso(self, tipo, texto, grupo, regra):
        self.assertEqual(classificar(tipo, texto), (grupo, regra), texto[:80])

    # Grupo 1
    def test_indicacao_de_bairro(self):  # ata
        self.caso("INDICACAO", "OPERAÇÃO TAPA -BURACOS NO BAIRRO RESIDENCIAL GIRASSOL", "melhorias", "R6")

    def test_indicacao_da_cidade_toda_tambem_e_grupo_1(self):  # ata
        self.caso("INDICACAO", "CONTRATAÇÃO DE MÉDICO ESPECIALISTA EM GERIATRIA PARA ATENDIMENTO À POPULAÇÃO IDOSA",
                  "melhorias", "R6")

    def test_indicacao_nunca_vira_homenagem(self):  # exemplo
        self.caso("INDICACAO", "DENOMINA A PRAÇA DO BAIRRO SANTA ELIZA", "melhorias", "R6")

    # Grupo 2
    def test_requerimento_de_informacao(self):  # ata
        self.caso("REQUERIMENTO", "SOLICITANDO AO SENHOR PREFEITO MUNICIPAL, INFORMAÇÕES SOBRE O SISTEMA DE "
                  "ESCOAMENTO DE ÁGUAS PLUVIAIS NA RUA PASCOAL POLI", "perguntas", "R5")

    def test_requerimento_que_cita_denominacao_continua_pergunta(self):  # exemplo
        self.caso("REQUERIMENTO", "SOLICITANDO INFORMAÇÕES SOBRE A DENOMINAÇÃO DE RUA DO LOTEAMENTO",
                  "perguntas", "R5")

    def test_requerimento_de_pauta_vai_para_outros(self):  # ata
        self.caso("REQUERIMENTO", "SOLICITANDO AO EGRÉGIO PLENÁRIO A INCLUSÃO DO PROJETO DE LEI Nº 1.864 E SUAS "
                  "RESPECTIVAS EMENDAS, NA PAUTA DA ORDEM DO DIA DA PRESENTE SESSÃO ORDINÁRIA", "outros", "R4")

    def test_requerimento_de_voto_de_pesar(self):  # exemplo
        self.caso("REQUERIMENTO", "VOTO DE PESAR PELO FALECIMENTO DO SENHOR FULANO", "homenagens", "R3")

    # Grupo 3
    def test_mocao_de_congratulacoes(self):  # ata
        self.caso("MOCAO", "PROJETO DE MOÇÃO Nº 422, DE AUTORIA DO NOBRE VEREADOR OSVANDO FERREIRA DOS SANTOS, DE "
                  "CONGRATULAÇÕES, A TODOS OS MEMBROS DA SECRETARIA DE SAÚDE BUCAL", "homenagens", "R1")

    def test_titulo_de_cidadao(self):  # ata
        self.caso("PDL", "PROJETO DE DECRETO LEGISLATIVO Nº 475, DE AUTORIA DO NOBRE VEREADOR OSVANDO FERREIRA DOS "
                  "SANTOS, QUE CONCEDE TÍTULO DE CIDADÃO ITUPEVENSE AO SENHOR OZEAS FERREIRA DA SILVA",
                  "homenagens", "R7")

    def test_nome_de_estrada(self):  # SAPL, 2016
        self.caso("PL", "DENOMINA A ESTRADA MUNICIPAL IVA-136, LOCALIZADA NESTE MUNICÍPIO DE ITUPEVA",
                  "homenagens", "R7")

    def test_data_comemorativa(self):  # exemplo
        self.caso("PL", "PROJETO DE LEI Nº 1.900, QUE INSTITUI O DIA MUNICIPAL DO VOLUNTARIADO", "homenagens", "R7")

    # Grupo 4
    def test_projeto_do_executivo(self):  # ata
        self.caso("PLC", "PROJETO DE LEI COMPLEMENTAR Nº 692, DE AUTORIA DO EXECUTIVO, QUE DISPÕE SOBRE A FIXAÇÃO "
                  "DOS VENCIMENTOS DOS CONSELHEIROS TUTELARES", "leis", "R8")

    def test_emenda_de_vereador(self):  # ata
        self.caso("EMENDA", "PROJETO DE EMENDA ADITIVA Nº 01, DE AUTORIA DO NOBRE VEREADOR JOEL MARANHÃO, QUE "
                  "ACRESCENTA DISPOSITIVOS AO PROJETO DE LEI Nº 1860", "leis", "R8")

    def test_programa_denominado_nao_e_homenagem(self):  # exemplo: "DENOMINADO" não é "DENOMINA"
        self.caso("PL", "INSTITUI O PROGRAMA DENOMINADO MERCADINHO SOLIDÁRIO", "leis", "R8")

    # Grupo 5
    def test_mocao_de_repudio(self):  # exemplo
        self.caso("MOCAO", "PROJETO DE MOÇÃO Nº 430, DE REPÚDIO AO AUMENTO DA TARIFA", "outros", "R2")

    def test_tipo_desconhecido_vai_para_outros(self):
        self.caso("OUTRO", "QUALQUER TEXTO", "outros", "R9")

    def test_tipo_invalido_e_erro(self):
        with self.assertRaises(ValueError):
            classificar("VEREADOR", "x")


class TestMesmaRegraParaTodos(unittest.TestCase):
    def test_classificar_nao_depende_do_autor(self):
        """Só o nome do autor muda; o grupo tem de ser o mesmo."""
        base = "PROJETO DE MOÇÃO Nº 1, DE AUTORIA DO NOBRE VEREADOR {}, DE CONGRATULAÇÕES À EQUIPE DA UBS"
        nomes = ["OSVANDO", "JOSI MOURA", "MARCÃO MARCHI", "JUBA", "CÉSAR FARALI"]
        self.assertEqual(len({classificar("MOCAO", base.format(n)) for n in nomes}), 1)

    def test_regras_cobrem_todos_os_grupos_e_terminam_em_regra_geral(self):
        self.assertEqual({r.grupo for r in REGRAS}, {g["id"] for g in GRUPOS})
        self.assertIsNone(REGRAS[-1].tipos)
        self.assertIsNone(REGRAS[-1].padrao)

    def test_todo_tipo_tem_grupo(self):
        for tipo in TIPOS:
            grupo, _ = classificar(tipo, "")
            self.assertIn(grupo, {g["id"] for g in GRUPOS})


class TestTipoEAutoria(unittest.TestCase):
    def test_tipos(self):
        casos = {
            "PROJETO DE LEI COMPLEMENTAR Nº 692": "PLC",
            "PROJETO DE LEI Nº 1.864": "PL",
            "PROJETO DE DECRETO LEGISLATIVO Nº 475": "PDL",
            "PROJETO DE MOÇÃO Nº 422": "MOCAO",
            "PROJETO DE EMENDA A LEI ORGÂNICA MUNICIPAL DE ITUPEVA Nº 37": "ELOM",
            "PROJETO DE EMENDA MODIFICATIVA Nº 01": "EMENDA",
            "PROJETO DE SUBEMENDA Nº 02": "EMENDA",
            "PROJETO MODIFICATIVO Nº 03": "EMENDA",
        }
        for titulo, tipo in casos.items():
            self.assertEqual(tipo_da_materia(titulo), tipo, titulo)

    def test_autor_do_vereador(self):  # ata
        m = materia_do_item("TURNO ÚNICO DE DISCUSSÃO E VOTAÇÃO AO PROJETO DE DECRETO LEGISLATIVO Nº 475, DE AUTORIA "
                            "DO NOBRE VEREADOR OSVANDO FERREIRA DOS SANTOS, QUE CONCEDE TÍTULO DE CIDADÃO")
        self.assertEqual((m["tipo"], m["tipo_de_autor"], m["autor_na_ata"]),
                         ("PDL", "vereador", "NOBRE VEREADOR OSVANDO FERREIRA DOS SANTOS"))

    def test_autor_do_projeto_pai_nao_e_atribuido_a_emenda(self):  # ata
        m = materia_do_item("TURNO ÚNICO DE DISCUSSÃO E VOTAÇÃO AO PROJETO DE EMENDA MODIFICATIVA Nº 01 AO PROJETO "
                            "DE LEI Nº 1.864, DE AUTORIA DO EXECUTIVO, QUE ACRESCENTA DISPOSITIVOS")
        self.assertEqual((m["tipo"], m["tipo_de_autor"]), ("EMENDA", "nao_informado"))

    def test_autoria_coletiva(self):  # ata
        m = materia_do_item("PRIMEIRO TURNO DE DISCUSSÃO E VOTAÇÃO AO PROJETO DE EMENDA A LEI ORGÂNICA MUNICIPAL DE "
                            "ITUPEVA Nº 37, DE AUTORIA DOS VEREADORES SIGNATÁRIOS, QUE ALTERA A REDAÇÃO")
        self.assertEqual(m["tipo_de_autor"], "coletiva")

    def test_comissao_com_virgula_no_nome(self):  # ata
        m = materia_do_item("AO PROJETO DE SUBEMENDA Nº 01, DE AUTORIA DA COMISSÃO DE ECONOMIA, FINANÇAS E "
                            "ORÇAMENTO, QUE ALTERA DISPOSITIVOS DA EMENDA MODIFICATIVA Nº 01")
        self.assertEqual((m["tipo_de_autor"], m["autor_na_ata"]),
                         ("comissao", "COMISSÃO DE ECONOMIA, FINANÇAS E ORÇAMENTO"))

    def test_mesma_emenda_em_sessoes_diferentes_tem_a_mesma_chave(self):  # atas de 22/09 e 04/11
        a = materia_do_item("AO PROJETO DE EMENDA MODIFICATIVA Nº 01 DE AUTORIA DO NOBRE VEREADOR DUZINHO, AO PROJETO "
                            "DE LEI COMPLEMENTAR Nº 677, DE AUTORIA DO EXECUTIVO")
        b = materia_do_item("COM REDAÇÃO FINAL AO PROJETO DE EMENDA MODIFICATIVA Nº 01 DE AUTORIA DO NOBRE VEREADOR "
                            "DUZINHO, QUE ALTERA DISPOSITIVOS DO PROJETO DE LEI COMPLEMENTAR Nº 677")
        self.assertEqual(a["chave"], b["chave"])
        self.assertNotEqual(a["chave"], chave("PROJETO DE EMENDA MODIFICATIVA Nº 01", "PROJETO DE LEI Nº 1.864"))

    def test_subemendas_de_mesmo_numero_a_emendas_diferentes_nao_se_misturam(self):  # ata de 04/11
        a = materia_do_item("AO PROJETO DE SUBEMENDA Nº 01, DE AUTORIA DA COMISSÃO DE ECONOMIA, FINANÇAS E ORÇAMENTO, "
                            "QUE ALTERA DISPOSITIVOS DA EMENDA MODIFICATIVA Nº 01, DE AUTORIA DO NOBRE VEREADOR "
                            "DUZINHO, AO PROJETO DE LEI COMPLEMENTAR Nº 677")
        b = materia_do_item("AO PROJETO DE SUBEMENDA Nº 01 DE AUTORIA DA COMISSÃO DE ECONOMIA, FINANÇAS E ORÇAMENTO, "
                            "QUE ALTERA DISPOSITIVOS DA EMENDA MODIFICATIVA Nº 02, DE AUTORIA DA COMISSÃO DE OBRAS, "
                            "AO PROJETO DE LEI COMPLEMENTAR Nº 677")
        self.assertNotEqual(a["chave"], b["chave"])
        self.assertTrue(a["chave"].endswith("LEI COMPLEMENTAR N 677"), a["chave"])

    def test_adentrado_separa_autor_e_ementa(self):
        self.assertEqual(separar_autor_adentrado("PREFEITO ALTERA DISPOSITIVOS NA LEI Nº 1.696", []),
                         ("PREFEITO", "ALTERA DISPOSITIVOS NA LEI Nº 1.696"))
        self.assertEqual(  # exemplo
            separar_autor_adentrado("VEREADORA JOSI MOURA DENOMINA A PRAÇA X", ["Josi Moura", "Ju Albuquerque"]),
            ("VEREADORA JOSI MOURA", "DENOMINA A PRAÇA X"))
        self.assertEqual(separar_autor_adentrado("VEREADOR DESCONHECIDO INSTITUI Y", ["Juba"]),
                         (None, "VEREADOR DESCONHECIDO INSTITUI Y"))

    def test_veto_e_materia_propria_do_executivo(self):  # ata de 10/02/2026
        a = materia_do_item("TURNO ÚNICO DE DISCUSSÃO E VOTAÇÃO AO VETO TOTAL AO PROJETO DE LEI 1.085, DE AUTORIA "
                            "DOS NOBRES VEREADORES CÉSAR FARALLI E PRIMO DO HORTÊNSIA, QUE AUTORIZA ...")
        self.assertEqual((a["tipo"], a["tipo_de_autor"], a["titulo"]),
                         ("VETO", "executivo", "Veto total ao Projeto de lei 1.085"))
        self.assertEqual(classificar(a["tipo"], a["texto"]), ("leis", "R8"))
        # o veto é outra matéria: não se confunde com o próprio projeto
        self.assertNotEqual(a["chave"], materia_do_item("PROJETO DE LEI Nº 1.085, DE AUTORIA DO EXECUTIVO")["chave"])

    def test_numero_sem_n(self):  # ata de 10/02/2026: "PROJETO DE LEI 1.819", sem "Nº"
        self.assertEqual(materia_do_item("AO PROJETO DE LEI 1.819, QUE ESTABELECE O PPA")["chave"],
                         materia_do_item("AO PROJETO DE LEI Nº 1.819, QUE ESTABELECE O PPA")["chave"])

    def test_coautores(self):  # atas de 2026
        self.assertEqual(separar_coautores("MARCIO GALLO E PRIMO DO HORTÊNSIAS"), ["MARCIO GALLO", "PRIMO DO HORTÊNSIAS"])
        self.assertEqual(separar_coautores("VEREADOR EZEQUIEL ALVES DE OLIVEIRA E VEREADOR CHICÃO DO DIRETO"),
                         ["EZEQUIEL ALVES DE OLIVEIRA", "CHICÃO DO DIRETO"])
        self.assertEqual(separar_coautores("CHICÃO DO DIRETO E DA NOBRE VEREADORA JU ALBUQUERQUE"),
                         ["CHICÃO DO DIRETO", "JU ALBUQUERQUE"])
        self.assertEqual(separar_coautores("NOBRE VEREADORA JOSI MOURA"), ["JOSI MOURA"])


if __name__ == "__main__":
    unittest.main()
