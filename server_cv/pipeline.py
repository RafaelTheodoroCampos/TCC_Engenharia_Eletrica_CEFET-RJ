import threading
import time
from dataclasses import dataclass

import cv2

from .reconhecimento import LeituraPlaca, ReconhecedorPlaca
from .visualizacao import montar_frame_apresentavel


@dataclass(frozen=True)
class QuadroProcessado:
    """Resultado de um quadro, numerado: o controle usa o numero para saber o que e novo."""

    numero: int              # cresce a cada quadro processado
    leitura: LeituraPlaca
    largura: int             # tamanho do quadro, para o erro em pixels
    altura: int


class PipelinePlacas:
    """
    Loop unico de processamento: captura -> deteccao -> OCR -> desenho.

    Roda numa thread propria e publica o resultado do quadro mais recente
    (leitura e quadro anotado em JPEG). Painel web, API, controle do PTZ e
    envio ao CLP sao so consumidores: nenhum deles roda outro detector.
    """

    def __init__(self, video_stream, reconhecedor: ReconhecedorPlaca):
        self.video_stream = video_stream
        self.reconhecedor = reconhecedor
        self._ultimo_quadro: QuadroProcessado | None = None
        self._quadro_jpeg = None
        self._novo_quadro = threading.Condition()

    def iniciar(self):
        threading.Thread(target=self._loop, daemon=True).start()
        return self

    @property
    def ultima_leitura(self) -> LeituraPlaca | None:
        with self._novo_quadro:
            return self._ultimo_quadro.leitura if self._ultimo_quadro else None

    @property
    def ultimo_quadro_anotado(self) -> bytes | None:
        """JPEG do quadro mais recente com o desenho (caixa, status, Zoom Digital): o "print" da deteccao."""
        with self._novo_quadro:
            return self._quadro_jpeg

    @property
    def numero_atual(self) -> int:
        """Numero do ultimo quadro processado (0 antes do primeiro)."""
        with self._novo_quadro:
            return self._ultimo_quadro.numero if self._ultimo_quadro else 0

    def aguardar_quadro(self, apos: int, timeout: float) -> QuadroProcessado | None:
        """
        Bloqueia ate existir um quadro processado com numero > `apos` e o devolve
        (None se passar `timeout` segundos). O controle chama com o numero do ultimo
        quadro visto antes de mover: garante que a proxima medida ja reflete o movimento.
        """
        with self._novo_quadro:
            pronto = self._novo_quadro.wait_for(
                lambda: self._ultimo_quadro is not None and self._ultimo_quadro.numero > apos, timeout
            )
            return self._ultimo_quadro if pronto else None

    def quadros_anotados(self):
        """Gera cada novo quadro anotado (JPEG) assim que fica pronto."""
        while True:
            with self._novo_quadro:
                self._novo_quadro.wait()
                quadro = self._quadro_jpeg
            yield quadro

    def _loop(self):
        numero = 0
        fps_suavizado = None
        tempo_anterior = time.time()

        for frame in self.video_stream.frames():
            # Antes de desenhar: o recorte da placa nao pode sair com o overlay por cima.
            boxes, leitura = self.reconhecedor.processar(frame)

            agora = time.time()
            fps_instantaneo = 1 / max(agora - tempo_anterior, 1e-6)
            tempo_anterior = agora
            fps_suavizado = fps_instantaneo if fps_suavizado is None else fps_suavizado * 0.9 + fps_instantaneo * 0.1

            ok, buffer = cv2.imencode(".jpg", montar_frame_apresentavel(frame, boxes, leitura, fps_suavizado))
            numero += 1
            altura, largura = frame.shape[:2]
            with self._novo_quadro:
                self._ultimo_quadro = QuadroProcessado(numero, leitura, largura, altura)
                if ok:
                    self._quadro_jpeg = buffer.tobytes()
                self._novo_quadro.notify_all()
