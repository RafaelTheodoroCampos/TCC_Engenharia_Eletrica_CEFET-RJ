from ..captura.video_stream import VideoStream
from ..ptz.cliente_ptz import ClientePTZ
from ..roi.detector import DetectorROI
from ..ocr.leitor_placa import LeitorPlaca


class LoopControle:

    def __init__(
        self,
        video_stream: VideoStream,
        cliente_ptz: ClientePTZ,
        detector_roi: DetectorROI | None = None,
        leitor_placa: LeitorPlaca | None = None,
    ):
        self.video_stream = video_stream
        self.cliente_ptz = cliente_ptz
        self.detector_roi = detector_roi
        self.leitor_placa = leitor_placa

    def executar(self):
        for frame in self.video_stream.frames():
            deteccoes = self._detectar(frame)
            self._decidir_e_agir(frame, deteccoes)

    def _detectar(self, frame):
        if self.detector_roi is None:
            return []
        return self.detector_roi.detectar(frame)

    def _decidir_e_agir(self, frame, deteccoes):
        # ponto de extensao futuro: decidir ajuste de PTZ (self.cliente_ptz) a partir
        # das deteccoes, e acionar self.leitor_placa quando a placa estiver enquadrada.
        raise NotImplementedError
