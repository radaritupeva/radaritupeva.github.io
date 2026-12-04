"""Testes do painel da Prefeitura (scraper/prefeitura.py), com arquivos pequenos no formato do TCE-SP. Rodar com:
    C:\\Tools\\python-envs\\itupeva\\Scripts\\python.exe -m unittest discover -s tests -v
"""
import io
import json
import sys
import unittest
import zipfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scraper"))

import prefeitura as p  # noqa: E402

PREF = "PREFEITURA MUNICIPAL DE ITUPEVA"
CAMARA = "CÂMARA MUNICIPAL DE ITUPEVA"
CAB_D = ("ds_orgao;mes_referencia;tp_despesa;nr_empenho;identificador_despesa;ds_despesa;vl_despesa;"
         "ds_funcao_governo;ds_modalidade_lic;ds_elemento;historico_despesa")
CAB_R = "ds_orgao;mes_referencia;ds_subcategoria;ds_dd2;vl_arrecadacao"


def zipar(cabecalho, linhas):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("dados.csv", "\n".join([cabecalho, *linhas]).encode("latin-1"))
    return buf.getvalue()


def desp(orgao, mes, evento, ident, nome, valor, funcao="SAÚDE", modalidade="PREGÃO ELETRÔNICO",
         elemento="33903999 - OUTROS SERVIÇOS DE TERCEIROS - PESSOA JURÍDICA"):
    return f"{orgao};{mes};{evento};1-2026;{ident};{nome};{valor};{funcao};{modalidade};{elemento};histórico livre"


DESPESAS = [
    desp(PREF, 1, "Empenhado", "CNPJ - PESSOA JURÍDICA - 11111111000111", "EMPRESA A", "1000,00"),
    desp(PREF, 1, "Anulação", "CNPJ - PESSOA JURÍDICA - 11111111000111", "EMPRESA A", "100,00"),
    desp(PREF, 1, "Valor Liquidado", "CNPJ - PESSOA JURÍDICA - 11111111000111", "EMPRESA A", "900,00"),
    desp(PREF, 1, "Valor Pago", "CNPJ - PESSOA JURÍDICA - 11111111000111", "EMPRESA A", "900,00"),
    desp(PREF, 2, "Empenhado", "CNPJ - PESSOA JURÍDICA - 45780061000157", "MUNICIPIO DE ITUPEVA", "5.000,00",
         funcao="EDUCAÇÃO", modalidade="OUTROS/NÃO APLICÁVEL", elemento="31901101 - VENCIMENTOS E SALÁRIOS"),
    desp(PREF, 2, "Valor Pago", "CNPJ - PESSOA JURÍDICA - 45780061000157", "MUNICIPIO DE ITUPEVA", "5.000,00",
         funcao="EDUCAÇÃO", modalidade="OUTROS/NÃO APLICÁVEL", elemento="31901101 - VENCIMENTOS E SALÁRIOS"),
    desp(PREF, 2, "Empenhado", "PESSOA FÍSICA - 853378", "FULANA DE TAL", "300,00",
         elemento="33903615 - LOCAÇÃO DE IMÓVEIS"),
    desp(PREF, 2, "Valor Pago", "PESSOA FÍSICA - 853378", "FULANA DE TAL", "300,00",
         elemento="33903615 - LOCAÇÃO DE IMÓVEIS"),
    desp(CAMARA, 1, "Empenhado", "CNPJ - PESSOA JURÍDICA - 22222222000122", "EMPRESA DA CAMARA", "700,00"),
    desp(CAMARA, 1, "Valor Pago", "CNPJ - PESSOA JURÍDICA - 22222222000122", "EMPRESA DA CAMARA", "700,00"),
]
# empenhado líquido do município: 1000 − 100 + 5000 + 300 + 700 (Câmara) = 6900
RECEITAS = [
    f"{PREF};1;11000000 - Impostos, Taxas e Contribuições de Melhoria;11125000 - Imposto sobre a Propriedade Predial e Territorial Urbana;4.000,00",
    f"{PREF};2;17000000 - Transferências Correntes;17115100 - Cota-Parte do Fundo de Participação dos Municípios - FPM;3000,00",
    f"{PREF};2;17000000 - Transferências Correntes;17115100 - Cota-Parte do Fundo de Participação dos Municípios - FPM;-600,00",
    f"{PREF};2;11000000 - Impostos, Taxas e Contribuições de Melhoria;11125300 - Impostos sobre Transmissão \"Inter Vivos\" de Bens Imóveis;100,00",
    "INSTITUTO DE PREVIDÊNCIA;1;10000000 - Receitas Correntes;12150100 - Contribuição do Servidor Civil;500,00",
]
# receita do município: 4000 + 3000 − 600 + 100 + 500 = 7000
PAGINA = """<div>Receita Total: R$7.000,00</div><div>Despesa Total: R$6.900,00</div>
<table><tr><td>Despesa Detalhada</td><td>25/11/2026</td></tr></table>"""


def ano(pagina=PAGINA, despesas=DESPESAS, receitas=RECEITAS):
    return p.resumir_ano(2026, pagina, zipar(CAB_D, despesas), zipar(CAB_R, receitas))


class TestLeitura(unittest.TestCase):
    def test_centavos(self):
        self.assertEqual(p.centavos("1.234.567,89"), 123456789)
        self.assertEqual(p.centavos("1234567,89"), 123456789)
        self.assertEqual(p.centavos("-0,01"), -1)
        self.assertEqual(p.centavos("10"), 1000)
        with self.assertRaises(p.DadosInvalidos):
            p.centavos("abc")

    def test_pagina(self):
        self.assertEqual(p.ler_pagina(PAGINA), {"receita_total": 700000, "despesa_total": 690000,
                                                "atualizado_em": "25/11/2026"})
        with self.assertRaises(p.DadosInvalidos):
            p.ler_pagina("<p>Em manutenção</p>")

    def test_grupo_natureza_pelo_segundo_digito(self):
        self.assertEqual(p.grupo_natureza("31901101 - VENCIMENTOS"), "Pessoal e encargos sociais")
        self.assertEqual(p.grupo_natureza("44905199 - OBRAS"), "Investimentos")
        self.assertEqual(p.grupo_natureza("46907199 - AMORTIZAÇÕES"), "Amortização da dívida")
        with self.assertRaises(p.DadosInvalidos):
            p.grupo_natureza("39000000 - ?")

    def test_coluna_ausente(self):
        with self.assertRaises(p.DadosInvalidos):
            p.ler_csv(zipar("ds_orgao;mes_referencia", ["x;1"]), p.COLUNAS_DESPESAS)

    def test_sem_codigo_desfaz_entidades(self):
        self.assertEqual(p.sem_codigo('11125300 - Impostos &quot;Inter Vivos&quot;'), 'Impostos "Inter Vivos"')


class TestResumo(unittest.TestCase):
    def setUp(self):
        self.a = ano()
        self.d = self.a["despesas"]
        self.r = self.a["receitas"]

    def test_so_a_prefeitura_entra_no_resumo(self):
        self.assertEqual(self.d["total"], {"empenhado": 6200.0, "liquidado": 900.0, "pago": 6200.0})
        self.assertEqual(self.r["total"], 6500.0)
        nomes = json.dumps(self.a, ensure_ascii=False)
        self.assertNotIn("EMPRESA DA CAMARA", nomes)

    def test_anulacao_desconta_do_empenhado(self):
        jan = next(m for m in self.d["por_mes"] if m["mes"] == 1)
        self.assertEqual(jan, {"mes": 1, "empenhado": 900.0, "liquidado": 900.0, "pago": 900.0})

    def test_deducao_entra_negativa(self):
        fpm = next(x for x in self.r["principais"] if x["nome"].startswith("Cota-Parte do Fundo"))
        self.assertEqual(fpm["arrecadado"], 2400.0)

    def test_pessoa_fisica_sem_nome(self):
        self.assertNotIn("FULANA", json.dumps(self.a, ensure_ascii=False))
        self.assertEqual(self.d["credores"]["pessoas_fisicas"], {"quantidade": 1, "pago": 300.0})

    def test_folha_do_municipio_fora_da_lista_de_credores(self):
        c = self.d["credores"]
        self.assertEqual(c["folha_municipio"], 5000.0)
        self.assertEqual([x["nome"] for x in c["principais"]], ["EMPRESA A"])

    def test_historico_nao_e_copiado(self):
        self.assertNotIn("histórico livre", json.dumps(self.a, ensure_ascii=False))

    def test_agrupamentos(self):
        self.assertEqual([x["nome"] for x in self.d["por_funcao"]], ["EDUCAÇÃO", "SAÚDE"])
        self.assertEqual({x["nome"]: x["pago"] for x in self.d["por_grupo"]},
                         {"Pessoal e encargos sociais": 5000.0, "Outras despesas correntes": 1200.0})
        self.assertEqual(self.d["por_modalidade"][0], {"nome": "OUTROS/NÃO APLICÁVEL", "empenhado": 5000.0})
        self.assertEqual([x["nome"] for x in self.r["por_tipo"]],
                         ["Impostos, Taxas e Contribuições de Melhoria", "Transferências Correntes"])

    def test_fonte_e_conferencia(self):
        self.assertTrue(self.a["conferencia"]["confere"])
        self.assertEqual(self.a["meses"], [1, 2])
        self.assertEqual(self.a["fonte"]["pagina"], "https://transparencia.tce.sp.gov.br/municipio/itupeva/2026")


class TestConferencia(unittest.TestCase):
    def test_total_diferente_do_tce_barra_o_ano(self):
        with self.assertRaises(p.DadosInvalidos):
            ano(pagina=PAGINA.replace("7.000,00", "7.000,01"))
        with self.assertRaises(p.DadosInvalidos):
            ano(despesas=DESPESAS[:-2])  # sem as linhas da Câmara a soma do município não bate

    def test_evento_desconhecido(self):
        with self.assertRaises(p.DadosInvalidos):
            ano(despesas=DESPESAS + [desp(PREF, 3, "Estorno", "CNPJ - X - 1", "X", "1,00")])


class FalsoCliente:
    def __init__(self, falhar=()):
        self.falhar = set(falhar)

    def html(self, url):
        self._checar(url)
        return PAGINA

    def get(self, url):
        self._checar(url)
        return zipar(CAB_D, DESPESAS) if "despesas" in url else zipar(CAB_R, RECEITAS)

    def _checar(self, url):
        if any(f"/{a}" in url or f"-{a}." in url for a in self.falhar):
            raise OSError("fora do ar")


class TestColeta(unittest.TestCase):
    def test_coleta_os_anos_do_mandato(self):
        d = p.coletar(FalsoCliente(), None, date(2026, 12, 4), [])
        self.assertEqual([a["ano"] for a in d["anos"]], [2026, 2025])

    def test_falha_sem_versao_anterior_barra(self):
        with self.assertRaises(p.DadosInvalidos):
            p.coletar(FalsoCliente(falhar=[2026]), None, date(2026, 12, 4), [])

    def test_falha_mantem_versao_anterior_com_alerta(self):
        anterior = {"anos": [{"ano": 2026, "meses": [1], "marca": "antes"}]}
        alertas = []
        d = p.coletar(FalsoCliente(falhar=[2026]), anterior, date(2026, 12, 4), alertas)
        self.assertEqual(d["anos"][0].get("marca"), "antes")
        self.assertEqual(len(alertas), 1)

    def test_queda_de_meses_mantem_versao_anterior(self):
        anterior = {"anos": [{"ano": 2026, "meses": [1, 2, 3], "marca": "antes"}]}
        alertas = []
        d = p.coletar(FalsoCliente(), anterior, date(2026, 12, 4), alertas)
        self.assertEqual(d["anos"][0].get("marca"), "antes")
        self.assertIn("meses", alertas[0])


PAGINA_PREFEITO = """<html><head><title>Prefeito Rog&#233;rio Cavalin - Prefeitura de Itupeva</title></head>
<body><img src="https://ecrie.com.br/sistema/conteudos/imagem/m_77_0_1_10012025161509.jpeg" alt="Prefeito">
<a href="https://ecrie.com.br/sistema/conteudos/imagem/m_77_0_1_10012025161509.jpeg">ampliar</a></body></html>"""


class TestExecutivo(unittest.TestCase):
    def test_nome_e_foto_da_pagina_oficial(self):
        self.assertEqual(p.ler_pagina_executivo(PAGINA_PREFEITO, "Prefeito"),
                         {"nome": "Rogério Cavalin",
                          "foto_url": "https://ecrie.com.br/sistema/conteudos/imagem/m_77_0_1_10012025161509.jpeg"})

    def test_titulo_sem_o_cargo_e_recusado(self):
        with self.assertRaises(p.DadosInvalidos):
            p.ler_pagina_executivo(PAGINA_PREFEITO, "Vice-prefeito")

    def test_mais_de_uma_foto_e_recusada(self):
        duas = PAGINA_PREFEITO + '<img src="https://ecrie.com.br/sistema/conteudos/imagem/m_77_0_1_99999999999999.jpg">'
        with self.assertRaises(p.DadosInvalidos):
            p.ler_pagina_executivo(duas, "Prefeito")

    def test_pagina_fora_do_ar_mantem_o_anterior(self):
        class Fora:
            def html(self, url):
                raise OSError("fora do ar")
        antes = [{"id": "prefeito", "cargo": "Prefeito", "nome": "Antes"}]
        alertas = []
        saida = p.coletar_executivo(Fora(), antes, alertas)
        self.assertEqual(saida, antes)  # o vice, sem versão anterior, simplesmente não aparece
        self.assertEqual(len(alertas), 2)


if __name__ == "__main__":
    unittest.main()
