"""Correcao de formato da placa (o que vai para o CLP) e espera por quadro novo no pipeline."""
import time
import unittest

import numpy as np

from server_cv.ocr.formato_placa import corrigir_formato, e_placa_valida
from server_cv.pipeline import PipelinePlacas
from server_cv.reconhecimento import LeituraPlaca


class TestFormatoPlaca(unittest.TestCase):

    def test_troca_letra_e_numero_conforme_a_posicao(self):
        casos = {
            "L5N4I49": "LSN4I49",   # 5 numa posicao de letra
            "A8C1234": "ABC1234",   # 8 numa posicao de letra
            "ABCI234": "ABC1234",   # I numa posicao de numero
            "ABC12O4": "ABC1204",   # O numa posicao de numero
            "ABC1D23": "ABC1D23",   # Mercosul valida: a 5a posicao aceita letra
        }
        for lido, esperado in casos.items():
            with self.subTest(lido=lido):
                self.assertEqual(corrigir_formato(lido), esperado)
                self.assertTrue(e_placa_valida(corrigir_formato(lido)))

    def test_tamanho_errado_nao_e_corrigido_nem_valido(self):
        self.assertEqual(corrigir_formato("ABC123"), "ABC123")
        self.assertFalse(e_placa_valida("ABC123"))


class VideoFalso:
    """Entrega `quantidade` quadros, um a cada `intervalo` segundos, e depois para."""

    def __init__(self, quantidade, intervalo=0.05):
        self.quantidade, self.intervalo = quantidade, intervalo

    def frames(self):
        for _ in range(self.quantidade):
            time.sleep(self.intervalo)
            yield np.zeros((48, 64, 3), np.uint8)


class ReconhecedorFalso:
    def processar(self, frame):
        return [], LeituraPlaca(time.time(), False, None)


class TestAguardarQuadro(unittest.TestCase):
    """Base do "olha e move": so devolve quadro posterior ao numero pedido, ou None no timeout."""

    def test_espera_quadro_posterior_e_respeita_o_timeout(self):
        pipeline = PipelinePlacas(VideoFalso(quantidade=4), ReconhecedorFalso()).iniciar()
        quadro = pipeline.aguardar_quadro(apos=2, timeout=2)
        self.assertEqual(quadro.numero, 3)
        self.assertEqual((quadro.largura, quadro.altura), (64, 48))
        self.assertIsNone(pipeline.aguardar_quadro(apos=10, timeout=0.3))   # o video parou no 4


if __name__ == "__main__":
    unittest.main()
