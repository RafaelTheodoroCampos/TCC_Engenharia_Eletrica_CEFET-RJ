"""VideoStream: nao repete frames e se recupera de uma leitura travada (sem rede, com capturas falsas)."""
import threading
import time
import unittest
from unittest import mock

import numpy as np

from server_cv.captura import video_stream
from server_cv.captura.video_stream import VideoStream


class CapturaFalsa:
    """Entrega `quantidade` frames (cada um com um valor diferente) e depois trava no read()."""

    def __init__(self, primeiro_valor, quantidade):
        self.valores = list(range(primeiro_valor, primeiro_valor + quantidade))
        self._liberar = threading.Event()

    def read(self):
        if self.valores:
            time.sleep(0.01)
            return True, np.full((4, 4, 3), self.valores.pop(0), dtype=np.uint8)
        self._liberar.wait()   # como o cv2.VideoCapture travado: so volta se liberado
        return False, None

    def release(self):
        self._liberar.set()


def coletar(stream, duracao_s):
    """Consome frames() numa thread por `duracao_s` e devolve o valor de cada frame recebido."""
    recebidos = []

    def consumir():
        for frame in stream.frames():
            recebidos.append(int(frame[0, 0, 0]))

    threading.Thread(target=consumir, daemon=True).start()
    time.sleep(duracao_s)
    stream.fechar()
    return recebidos


@mock.patch.multiple(video_stream, INTERVALO_WATCHDOG=0.05, TIMEOUT_SEM_FRAME=0.3, ESPERA_CONSUMIDOR_S=0.05)
class TestVideoStream(unittest.TestCase):

    def test_nao_repete_o_ultimo_frame_quando_o_pi_para_de_mandar(self):
        capturas = iter([CapturaFalsa(10, 3)] + [CapturaFalsa(0, 0) for _ in range(20)])
        stream = VideoStream("http://pi/video_feed", criar_captura=lambda _url: next(capturas))
        stream.abrir()
        self.assertEqual(coletar(stream, 1.0), [10, 11, 12])   # nada de 12, 12, 12...

    def test_leitura_travada_e_substituida_por_conexao_nova(self):
        capturas = iter([CapturaFalsa(10, 2), CapturaFalsa(50, 2)] + [CapturaFalsa(0, 0) for _ in range(20)])
        stream = VideoStream("http://pi/video_feed", criar_captura=lambda _url: next(capturas))
        stream.abrir()
        recebidos = coletar(stream, 1.5)
        self.assertEqual(recebidos[:2], [10, 11])
        self.assertIn(50, recebidos)   # o watchdog abriu a segunda conexao e o video voltou

    def test_frames_sao_copias(self):
        capturas = iter([CapturaFalsa(7, 1)] + [CapturaFalsa(0, 0) for _ in range(20)])
        stream = VideoStream("http://pi/video_feed", criar_captura=lambda _url: next(capturas))
        stream.abrir()
        frame = next(stream.frames())
        frame[:] = 0   # o consumidor desenha por cima
        self.assertEqual(int(stream._frame_atual[0, 0, 0]), 7)
        stream.fechar()


if __name__ == "__main__":
    unittest.main()
