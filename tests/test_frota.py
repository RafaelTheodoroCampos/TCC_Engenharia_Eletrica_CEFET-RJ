"""
Frota de placas recorrentes: resolução da leitura (corrige só com as três condições),
persistência no SQLite e a validação do operador alimentando a frota.
"""
import tempfile
import sqlite3
import unittest
from pathlib import Path

from server_cv.controle.leituras import RegistroLeituras
from server_cv.controle.tipos import LeituraConfirmada, PontoPatrulha
from server_cv.persistencia.banco import ESQUEMA, BancoDados
from server_cv.placas.resolucao import ResolvedorPlaca, SituacaoPlaca

CERTA = 0.99
DUVIDA = 0.6


def confiancas(texto, duvida_em=None):
    return tuple(DUVIDA if i == duvida_em else CERTA for i in range(len(texto)))


class FrotaFixa:
    def __init__(self, *placas):
        self._placas = set(placas)

    def placas(self):
        return self._placas


class TestResolucao(unittest.TestCase):

    def resolver(self, texto, frota, duvida_em=None, com_confianca=True):
        resolvedor = ResolvedorPlaca(FrotaFixa(*frota), limiar_confianca_caractere=0.9)
        return resolvedor.resolver(texto, confiancas(texto, duvida_em) if com_confianca else None)

    def test_troca_parecida_lida_com_duvida_e_corrigida(self):
        r = self.resolver("FEI5551", ["FBI5551"], duvida_em=1)
        self.assertEqual((r.placa, r.texto_lido, r.situacao), ("FBI5551", "FEI5551", SituacaoPlaca.CORRIGIDA))

    def test_sem_uma_das_tres_condicoes_so_sugere(self):
        casos = {
            "caractere lido com certeza": dict(texto="FEI5551", frota=["FBI5551"]),
            "sem a certeza do OCR": dict(texto="FEI5551", frota=["FBI5551"], duvida_em=1, com_confianca=False),
            "troca não parecida": dict(texto="FXI5551", frota=["FBI5551"], duvida_em=1),
            "duas placas a 1 caractere": dict(texto="FEI5551", frota=["FBI5551", "FFI5551"], duvida_em=1),
        }
        for nome, caso in casos.items():
            with self.subTest(nome):
                r = self.resolver(**caso)
                self.assertEqual((r.placa, r.situacao), (caso["texto"], SituacaoPlaca.A_REVISAR))
                self.assertIn("FBI5551", r.candidatos)

    def test_carretas_diferentes_lidas_com_certeza_nao_sao_fundidas(self):
        # FBI5557 e FBI5551 podem ser duas carretas reais.
        r = self.resolver("FBI5557", ["FBI5551"])
        self.assertEqual(r.placa, "FBI5557")
        self.assertNotEqual(r.situacao, SituacaoPlaca.CORRIGIDA)

    def test_placa_da_frota_e_placa_nova(self):
        self.assertEqual(self.resolver("FBI5551", ["FBI5551"]).situacao, SituacaoPlaca.DA_FROTA)
        self.assertEqual(self.resolver("SFF3J20", ["FBI5551"], duvida_em=1).situacao, SituacaoPlaca.NOVA)
        self.assertEqual(self.resolver("SFF3J20", []).situacao, SituacaoPlaca.NOVA)


def leitura(placa, horario=1_000_000.0):
    return LeituraConfirmada(placa, horario, 5, 5, PontoPatrulha(90, 90), (placa,) * 5, confianca=0.8)


class TestValidacaoAlimentaFrota(unittest.TestCase):

    def setUp(self):
        self.registro = RegistroLeituras(5)
        self.frota = self.registro.frota

    def test_acerto_inclui_e_desfazer_retira(self):
        self.registro.registrar(leitura("FBI5551"))
        self.registro.validar(1, True)
        self.assertTrue(self.frota.contem("FBI5551"))
        self.registro.validar(1, None)
        self.assertFalse(self.frota.contem("FBI5551"))   # clique errado não contamina a frota

    def test_erro_com_placa_correta_inclui_a_placa_digitada(self):
        self.registro.registrar(leitura("FEI5551"))
        registro = self.registro.validar(1, False, "FBI5551")
        self.assertEqual((registro.validacao, registro.placa_correta), (False, "FBI5551"))
        self.assertEqual(self.frota.placas(), {"FBI5551"})
        self.registro.validar(1, True)   # mudou de ideia: agora a leitura estava certa
        self.assertEqual(self.frota.placas(), {"FEI5551"})

    def test_placa_importada_nao_sai_ao_desfazer_validacao(self):
        self.frota.importar(["FBI5551"])
        self.registro.registrar(leitura("FBI5551"))
        self.registro.validar(1, True)
        self.registro.validar(1, None)
        self.assertTrue(self.frota.contem("FBI5551"))

    def test_importacao_normaliza_e_recusa_invalidas(self):
        resultado = self.frota.importar(["fbi-5551", "SFF 3J20", "FBI5551", "XYZ", ""])
        self.assertEqual(resultado.adicionadas, ["FBI5551", "SFF3J20"])
        self.assertEqual(resultado.ja_existiam, ["FBI5551"])
        self.assertEqual(resultado.invalidas, ["XYZ"])


class TestPersistencia(unittest.TestCase):

    def test_historico_validacao_e_frota_sobrevivem_ao_reinicio(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "harpilogix.db"
            registro = RegistroLeituras(5, banco=BancoDados(caminho))
            registro.registrar(leitura("FBI5551"))
            registro.validar(1, True)
            registro.frota.importar(["SFF3J20"])
            registro.banco._conexao.close()

            reaberto = RegistroLeituras(5, banco=BancoDados(caminho))
            self.assertEqual([(r.leitura.placa, r.validacao) for r in reaberto.historico()], [("FBI5551", True)])
            self.assertEqual(reaberto.frota.placas(), {"FBI5551", "SFF3J20"})
            self.assertTrue(reaberto.deve_ignorar("FBI5551", 1_000_000.0 + 60))
            reaberto.banco._conexao.close()


class TestMigracaoBanco(unittest.TestCase):

    def test_banco_antigo_ganha_certeza_ocr_e_continua_gravando(self):
        """Regressão: o banco da bancada foi criado sem a coluna certeza_ocr."""
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "antigo.db"
            antigo = sqlite3.connect(caminho)
            antigo.executescript(ESQUEMA.replace("    certeza_ocr     REAL,", ""))
            antigo.close()

            registro = RegistroLeituras(5, banco=BancoDados(caminho))
            registro.registrar(LeituraConfirmada("SFF3J20", 1.0, 5, 5, PontoPatrulha(90, 90), certeza_ocr=0.42))
            self.assertEqual(registro.historico()[0].leitura.certeza_ocr, 0.42)
            registro.banco._conexao.close()


if __name__ == "__main__":
    unittest.main()
