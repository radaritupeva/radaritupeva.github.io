"""Testes da busca por bairro/rua e do cruzamento de pedidos repetidos. Rodar com:
    C:\\Tools\\python-envs\\itupeva\\Scripts\\python.exe -m unittest discover -s tests -v

Os textos marcados como "ata" foram copiados das atas reais de 2026.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scraper"))

from locais import anotar, cruzar, diz_que_reitera, extrair_locais, temas  # noqa: E402
from poc_vereador import analisar_ata  # noqa: E402


def nomes(texto, conhecidos=None):
    return [(a["tipo"], a["nome"]) for a in extrair_locais(texto, conhecidos)]


class TestExtrairLocais(unittest.TestCase):
    def test_hortensias(self):  # ata
        self.assertIn(("bairro", "Parque das Hortênsias"),
                      nomes("INSTALAÇÃO DE LOMBADA NA RUA DAS ORQUÍDEAS, NO PARQUE DAS HORTÊNSIAS"))

    def test_medeiros_com_a_palavra_bairro(self):  # ata
        self.assertIn(("bairro", "Medeiros"),
                      nomes("RESTAURAÇÃO DE TRECHO DE ASFALTO DA ESTRADA MUNICIPAL ORESTE FAVOTTO "
                            "(COM ACESSO PELA VIA PAULO LEONE), NO BAIRRO MEDEIROS"))

    def test_sobrenome_em_nome_de_rua_nao_e_bairro(self):  # exemplo
        # "MEDEIROS" tem uma palavra só: sem "bairro" antes, não é tratado como bairro
        self.assertEqual(nomes("LIMPEZA NA RUA JOÃO MEDEIROS", {"MEDEIROS"}), [("via", "Rua João Medeiros")])

    def test_monte_serrat_e_nova_monte_serrat_sao_locais_diferentes(self):  # ata
        self.assertEqual(nomes("PODA DE ÁRVORES NO BAIRRO NOVA MONTE SERRAT", {"MONTE SERRAT", "NOVA MONTE SERRAT"}),
                         [("bairro", "Nova Monte Serrat")])
        self.assertEqual(nomes("PODA DE ÁRVORES NO BAIRRO MONTE SERRAT"), [("bairro", "Monte Serrat")])

    def test_lista_de_bairros(self):  # ata
        self.assertEqual(
            sorted(nomes("MANUTENÇÃO DAS ESTRADAS DE TERRA DOS BAIRROS SANTA ELIZA, GUACURI, NOVA ERA E CAFEZAL")),
            [("bairro", "Cafezal"), ("bairro", "Guacuri"), ("bairro", "Nova Era"), ("bairro", "Santa Eliza")])

    def test_ponto_encerra_o_nome(self):  # ata
        self.assertEqual(nomes("RECUPERAÇÃO DA QUADRA DE AREIA DO BAIRRO PACAEMBU I. INDICAM: OUTRA COISA"),
                         [("bairro", "Pacaembu I")])

    def test_bairro_da(self):  # ata
        self.assertEqual(nomes("RECUPERAÇÃO DA PAVIMENTAÇÃO NO BAIRRO DA MINA."), [("bairro", "Bairro da Mina")])

    def test_rua_do_bairro_nao_e_nome_de_rua(self):  # ata
        achados = nomes("NO ACESSO À PRIMEIRA RUA DO BAIRRO SANTA FÉ, BEM COMO LIMPEZA")
        self.assertEqual(achados, [("bairro", "Santa Fé")])

    def test_rua_e_bairro_no_mesmo_pedido(self):  # ata
        achados = nomes("IMPLANTAÇÃO DE REDUTOR DE VELOCIDADE NA RUA VICENTE FALCO, NO BAIRRO VALE DAS PEDRAS")
        self.assertEqual(achados, [("bairro", "Vale das Pedras"), ("via", "Rua Vicente Falco")])

    def test_bairro_conhecido_sem_a_palavra_bairro(self):  # ata
        self.assertIn(("bairro", "Vale das Pedras"),
                      nomes("INSTALAÇÃO DE LOMBADA NA AVENIDA MARCELO AZEVEDO GUIMARÃES, Nº 24, NO VALE DAS PEDRAS",
                            {"VALE DAS PEDRAS"}))

    def test_nome_de_predio_nao_vira_bairro(self):  # ata
        achados = nomes("SERVIÇOS DE TAPA- BURACOS NA VIA PAULO LEONE, NO SENTIDO DO HOSPITAL NOVA ERA", {"NOVA ERA"})
        self.assertEqual(achados, [("via", "Via Paulo Leone")])

    def test_expressao_generica_nao_e_local(self):  # exemplo
        self.assertEqual(nomes("ILUMINAÇÃO NA VIA PÚBLICA E NO PARQUE DA CIDADE"), [])

    def test_pedido_da_cidade_toda_fica_sem_local(self):  # ata
        self.assertEqual(nomes("CONTRATAÇÃO DE MÉDICO ESPECIALISTA EM GERIATRIA PARA ATENDIMENTO À POPULAÇÃO IDOSA"), [])

    def test_bairros_do_municipio_nao_e_bairro(self):  # ata
        self.assertEqual(nomes("MANUTENÇÃO DAS ESTRADAS DE TERRA NOS BAIRROS DO MUNICÍPIO"), [])
        self.assertEqual(nomes("LIMPEZA NO BAIRRO DA CIDADE"), [])
        self.assertEqual(nomes("TAPA-BURACOS NOS BAIRROS DO MUNICÍPIO DE ITUPEVA"), [])

    def test_mesmo_local_mesmo_id_com_e_sem_acento(self):  # exemplo
        a = extrair_locais("NO BAIRRO SANTA FÉ")[0]["id"]
        b = extrair_locais("NO BAIRRO SANTA FE")[0]["id"]
        self.assertEqual(a, b)


class TestTemas(unittest.TestCase):
    def test_temas(self):  # ata
        self.assertEqual(temas("OPERAÇÃO TAPA BURACO, PINTURA DE SOLO E LIMPEZA DE BUEIROS EM TODAS AS VIAS"),
                         ["pavimentacao", "drenagem", "limpeza"])
        self.assertEqual(temas("IMPLANTAÇÃO DE REDUTOR DE VELOCIDADE NA RUA VICENTE FALCO"), ["transito"])

    def test_limpeza_de_guias_nao_e_pavimentacao(self):  # ata
        self.assertEqual(temas("LIMPEZA DAS MARGENS, GUIAS E SARJETAS DA RUA MOACIR LOURENÇON"), ["limpeza"])

    def test_reiterando(self):  # ata
        self.assertTrue(diz_que_reitera("NO BAIRRO VALE DAS PEDRAS, REITERANDO O LADO DA QUADRA"))
        self.assertFalse(diz_que_reitera("NO BAIRRO VALE DAS PEDRAS"))


def materia(id_, texto, sessao, tipo="INDICACAO"):
    return {"id": id_, "tipo": tipo, "texto": texto, "ocorrencias": [{"sessao": sessao}]}


DATAS = {1: "06/10/2026", 2: "20/10/2026", 3: "20/10/2026"}


class TestCruzamento(unittest.TestCase):
    def test_mesmo_local_e_tema_em_datas_diferentes(self):
        ms = [materia("a", "TAPA-BURACO NAS RUAS DO JARDIM ALEGRIA", 1),
              materia("b", "TAPA BURACO E LIMPEZA DE BUEIROS NAS VIAS DO JARDIM ALEGRIA", 2)]
        r = anotar(ms, DATAS)["recorrencias"]
        self.assertEqual(r, [{"local": "jardim-alegria", "tema": "pavimentacao", "materias": ["a", "b"],
                              "datas": ["06/10/2026", "20/10/2026"]}])

    def test_mesma_data_nao_e_repeticao(self):
        ms = [materia("a", "TAPA-BURACO NO BAIRRO SANTA FÉ", 2), materia("b", "TAPA-BURACO NO BAIRRO SANTA FÉ", 3)]
        self.assertEqual(anotar(ms, DATAS)["recorrencias"], [])

    def test_tema_diferente_nao_e_repeticao(self):
        ms = [materia("a", "TAPA-BURACO NO BAIRRO SANTA FÉ", 1), materia("b", "PODA DE ÁRVORE NO BAIRRO SANTA FÉ", 2)]
        self.assertEqual(anotar(ms, DATAS)["recorrencias"], [])

    def test_local_diferente_nao_e_repeticao(self):
        ms = [materia("a", "TAPA-BURACO NO BAIRRO MONTE SERRAT", 1),
              materia("b", "TAPA-BURACO NO BAIRRO NOVA MONTE SERRAT", 2)]
        self.assertEqual(anotar(ms, DATAS)["recorrencias"], [])

    def test_so_pedidos_entram_no_cruzamento(self):
        ms = [materia("a", "TAPA-BURACO NO BAIRRO SANTA FÉ", 1),
              materia("b", "DISPÕE SOBRE ASFALTO NO BAIRRO SANTA FÉ", 2, tipo="PL")]
        out = anotar(ms, DATAS)
        self.assertEqual(out["recorrencias"], [])
        self.assertEqual(ms[1]["locais"], ["santa-fe"])  # mas o projeto aparece na busca pelo bairro

    def test_data_e_a_da_primeira_sessao(self):
        m = materia("a", "TAPA-BURACO NO BAIRRO SANTA FÉ", 2)
        m["ocorrencias"].append({"sessao": 1})
        m["locais"], m["temas"] = ["santa-fe"], ["pavimentacao"]
        n = {"id": "b", "locais": ["santa-fe"], "temas": ["pavimentacao"], "ocorrencias": [{"sessao": 3}]}
        self.assertEqual(cruzar([m, n], DATAS)[0]["datas"], ["06/10/2026", "20/10/2026"])

    def test_nao_depende_do_autor(self):
        ms = [materia("a", "TAPA-BURACO NO BAIRRO SANTA FÉ", 1), materia("b", "TAPA-BURACO NO BAIRRO SANTA FÉ", 2)]
        ms[0]["vereador"], ms[1]["vereador"] = 10, 30
        com_autor = anotar(ms, DATAS)["recorrencias"]
        for m in ms:
            m["vereador"] = None
        self.assertEqual(com_autor, anotar(ms, DATAS)["recorrencias"])


class TestGrupoDeIndicacoes(unittest.TestCase):
    def test_indicam_abre_um_novo_pedido(self):  # ata, sessão de 20/10/2026
        t = ("INDICAÇÕES: 440 A 442. AUTORIA: VEREADOR MÁRCIO GALLO INDICA: MANUTENÇÃO E NIVELAMENTO DAS ESTRADAS "
             "DE TERRA DOS BAIRROS GUACURI E NOVA ERA. INDICA: MANUTENÇÃO E RECUPERAÇÃO DA QUADRA DE AREIA DO BAIRRO "
             "PACAEMBU I. INDICAM: MANUTENÇÃO E REGULARIZAÇÃO DA ILUMINAÇÃO PÚBLICA NO BAIRRO SANTO ANTÔNIO II. "
             "O PRESIDENTE: ")
        ind = analisar_ata(t)["indicacoes"]
        self.assertEqual([i["numero"] for i in ind], [440, 441, 442])
        self.assertTrue(ind[2]["texto"].startswith("MANUTENÇÃO E REGULARIZAÇÃO DA ILUMINAÇÃO"))


if __name__ == "__main__":
    unittest.main()
