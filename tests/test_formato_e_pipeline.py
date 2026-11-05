"""Correcao de formato da placa (o que vai para o CLP) e espera por quadro novo no pipeline."""
import time
import unittest

import numpy as np

from server_cv.ocr.formato_placa import corrigir_formato, e_placa_valida
from server_cv.pipeline import PipelinePlacas
from server_cv.reconhecimento import LeituraPlaca, ReconhecedorPlaca
from server_cv.roi.tipos import BoundingBox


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


class TestReconhecedor(unittest.TestCase):

    def test_le_todas_as_placas_do_quadro_a_melhor_primeiro(self):
        # Duas carretas lado a lado: o controle precisa das duas, nao so da mais confiavel.
        caixas = [BoundingBox(10, 10, 60, 30, 0.7, "placa"), BoundingBox(100, 10, 150, 30, 0.9, "placa"),
                  BoundingBox(200, 10, 250, 30, 0.45, "placa")]   # a ultima abaixo do limiar do OCR
        detector = type("Det", (), {"detectar": lambda self, frame: caixas})()
        lidas = []
        leitor = type("Ocr", (), {"ler": lambda self, recorte: lidas.append(recorte) or "ABC1D23"})()
        _, leitura = ReconhecedorPlaca(detector, leitor, limiar_ocr=0.5).processar(np.zeros((48, 300, 3), np.uint8))

        self.assertEqual([p.bbox.score for p in leitura.placas], [0.9, 0.7, 0.45])
        self.assertEqual(leitura.bbox.score, 0.9)   # os campos de cima (API /deteccao) sao da melhor
        self.assertEqual(len(lidas), 2)              # OCR so nas que passam do limiar
        self.assertTrue(leitura.placas[1].formato_valido)
        self.assertIsNone(leitura.placas[2].texto)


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

    def test_erro_em_um_quadro_nao_para_o_pipeline(self):
        """Regressao: uma excecao no reconhecedor encerrava a thread e o sistema parava calado."""
        class ReconhecedorQueFalhaUmaVez(ReconhecedorFalso):
            chamadas = 0

            def processar(self, frame):
                self.chamadas += 1
                if self.chamadas == 2:
                    raise ValueError("recorte degenerado")
                return super().processar(frame)

        pipeline = PipelinePlacas(VideoFalso(quantidade=4), ReconhecedorQueFalhaUmaVez())
        with self.assertLogs("server_cv.pipeline", level="ERROR"):
            pipeline.iniciar()
            quadro = pipeline.aguardar_quadro(apos=2, timeout=2)
        self.assertEqual(quadro.numero, 3)   # 4 quadros, 1 com erro: os outros 3 seguiram
        self.assertLess(pipeline.idade_ultimo_quadro(), 2)


if __name__ == "__main__":
    unittest.main()
