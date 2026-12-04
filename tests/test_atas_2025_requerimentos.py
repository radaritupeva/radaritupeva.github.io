"""Testes de trechos reais das atas de 2025 com requerimentos e indicações emendados.

Rodar com:
    C:\\Tools\\python-envs\\itupeva\\Scripts\\python.exe -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scraper"))

from poc_vereador import analisar_ata  # noqa: E402


class TestRequerimentosEmendados(unittest.TestCase):
    # ata 239 (fev/2025), resumida: requerimentos sem "A SECRETÁRIA:" entre eles
    def test_sessao_presidida_por_mulher(self):  # ata 261 (23/09/2025): "A PRESIDENTE:"
        t = ("REQUERIMENTO Nº. 120/2025, DE AUTORIA DA NOBRE VEREADORA JOSI MOURA, SOLICITANDO AO SENHOR PREFEITO "
             "MUNICIPAL, INFORMAÇÕES SOBRE A COLETA DE LIXO. A PRESIDENTE: EM VOTAÇÃO, OS SENHORES VEREADORES QUE "
             "APROVAM PERMANEÇAM COMO SE ENCONTRAM APROVADO POR UNANIMIDADE DE 11 (ONZE) VOTOS. "
             "REQUERIMENTO Nº. 121/2025, DE AUTORIA DO NOBRE VEREADOR JOEL MARANHÃO, SOLICITANDO AO SENHOR PREFEITO "
             "MUNICIPAL, INFORMAÇÕES SOBRE A ILUMINAÇÃO. A PRESIDENTE: EM VOTAÇÃO, APROVADO POR UNANIMIDADE DE 11 (ONZE) VOTOS. "
             "A PRESIDENTE: PRIMEIRO ITEM DA ORDEM DO DIA TURNO ÚNICO.")
        reqs = analisar_ata(t)["requerimentos"]
        self.assertEqual(len(reqs), 2)
        self.assertTrue(all((r.get("resultado") or "").startswith("APROVADO") for r in reqs), reqs)

    def test_tres_requerimentos_emendados(self):
        t = ("A SECRETÁRIA A LEITURA DOS REQUERIMENTOS DE ALÇADA DO PLENÁRIO, QUE SERÃO DISCUTIDOS E VOTADOS. "
             "REQUERIMENTO Nº. 01/2025, DE AUTORIA DO NOBRE VEREADOR JOTA JÚNIOR, SOLICITANDO AO SENHOR PREFEITO "
             "MUNICIPAL, INFORMAÇÕES SOBRE A PRESTAÇÃO DE CONTAS DO HOSPITAL MUNICIPAL DE ITUPEVA. "
             "O PRESIDENTE: COM A PALAVRA O AUTOR DO REQUERIMENTO O VEREADOR JOTA JÚNIOR. "
             "O PRESIDENTE: EM VOTAÇÃO, OS SENHORES VEREADORES QUE APROVAM PERMANEÇAM COMO SE ENCONTRAM "
             "APROVADO POR UNANIMIDADE DE 12 (DOZE) VOTOS. "
             "REQUERIMENTO Nº. 02/2025, DE AUTORIA DO NOBRE VEREADOR EDUARDO DUZINHO, SOLICITANDO AO SENHOR PREFEITO "
             "MUNICIPAL, INFORMAÇÕES SOBRE O FORNECIMENTO DE MEDICAMENTOS NA REDE PÚBLICA. "
             "O PRESIDENTE: ESTE REQUERIMENTO FOI RETIRADO DE VOTAÇÃO PELO AUTOR. "
             "REQUERIMENTO Nº. 03/2025, DE AUTORIA DO NOBRE VEREADOR EDUARDO DUZINHO, SOLICITANDO AO SENHOR PREFEITO "
             "MUNICIPAL, INFORMAÇÕES SOBRE AS POLÍTICAS PÚBLICAS PARA PROMOVER O EMPREENDEDORISMO NO MUNICÍPIO. "
             "O PRESIDENTE: COM A PALAVRA O AUTOR DO REQUERIMENTO O VEREADOR EDUARDO DUZINHO. "
             "O PRESIDENTE: EM VOTAÇÃO, OS SENHORES VEREADORES QUE APROVAM PERMANEÇAM COMO SE ENCONTRAM "
             "APROVADO POR UNANIMIDADE DE 12 (DOZE) VOTOS. "
             "A SECRETÁRIA: PRÓXIMO ITEM DA PAUTA.")
        reqs = analisar_ata(t)["requerimentos"]
        self.assertEqual([r["numero"] for r in reqs], ["01/2025", "02/2025", "03/2025"])
        self.assertEqual([r["autor_na_ata"] for r in reqs],
                         ["JOTA JÚNIOR", "EDUARDO DUZINHO", "EDUARDO DUZINHO"])
        self.assertIn("FORNECIMENTO DE MEDICAMENTOS", reqs[1]["ementa"])
        self.assertNotIn("03/2025", reqs[1]["ementa"])  # o 2º não engole o 3º
        self.assertNotIn("PRESTAÇÃO DE CONTAS", reqs[1]["ementa"])
        self.assertIsNotNone(reqs[0]["resultado"])
        self.assertIn("APROVADO", reqs[0]["resultado"])
        self.assertIn("APROVADO", reqs[2]["resultado"])
        # 2º foi retirado de votação: RE_RESULTADO só conhece APROVADO/REJEITADO, então fica None
        self.assertIsNone(reqs[1]["resultado"])


class TestIndicacaoComMColado(unittest.TestCase):
    # ata 254 (17/06/2025), resumida: "MINDICA:" em vez de " INDICA:" logo depois do autor
    def test_autor_nao_engole_primeiro_pedido(self):
        t = ("INDICAÇÕES: 285 A 287. AUTORIA: VEREADOR PRIMO DO HORTÊNSIA MINDICA: REALIZAÇÃO DE ESTUDOS "
             "PARA IMPLANTAÇÃO DE ROTATÓRIA NA AVENIDA NELSON GULA, NA ENTRADA DO JARDIM ITÁLIA. "
             "INDICA: SUBSTITUIÇÃO DE LÂMPADA QUEIMADA E MANUTENÇÃO GERAL NA PRAÇA DO BAIRRO BOA ESPERANÇA. "
             "INDICA: REALIZAÇÃO DE VISTORIA TÉCNICA E LIMPEZA DO CÓRREGO PIRACATU. "
             "INDICAÇÕES: 267 A 269. AUTORIA: VEREADOR JOEL MARANHÃO INDICA: ELABORAÇÃO DE PROJETO DE LEI.")
        ind = analisar_ata(t)["indicacoes"]
        self.assertEqual(len(ind), 4)
        self.assertEqual([i["autor_na_ata"] for i in ind],
                         ["VEREADOR PRIMO DO HORTÊNSIA", "VEREADOR PRIMO DO HORTÊNSIA", "VEREADOR PRIMO DO HORTÊNSIA",
                          "VEREADOR JOEL MARANHÃO"])
        self.assertTrue(ind[0]["texto"].startswith("REALIZAÇÃO DE ESTUDOS PARA IMPLANTAÇÃO DE ROTATÓRIA"))
        self.assertNotIn("MINDICA", ind[0]["texto"])
        self.assertTrue(ind[1]["texto"].startswith("SUBSTITUIÇÃO DE LÂMPADA"))
        self.assertTrue(ind[2]["texto"].startswith("REALIZAÇÃO DE VISTORIA"))
        self.assertTrue(ind[3]["texto"].startswith("ELABORAÇÃO DE PROJETO DE LEI"))

    def test_palavra_terminada_em_indica_nao_quebra(self):
        t = ("INDICAÇÃO: 300. AUTORIA: VEREADOR DUZINHO INDICA: ESTUDOS PARA CONTRAINDICAÇÃO DE OBRAS "
             "E AMINDICA ORIGINAL DO TEXTO.")
        ind = analisar_ata(t)["indicacoes"]
        self.assertEqual(len(ind), 1)
        self.assertEqual(ind[0]["autor_na_ata"], "VEREADOR DUZINHO")
        self.assertIn("CONTRAINDICAÇÃO", ind[0]["texto"])
        self.assertIn("AMINDICA", ind[0]["texto"])


if __name__ == "__main__":
    unittest.main()
