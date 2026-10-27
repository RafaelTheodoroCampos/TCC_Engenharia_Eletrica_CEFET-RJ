import time
from dataclasses import dataclass

from .ocr.formato_placa import corrigir_formato, e_placa_valida
from .ocr.leitor_placa import LeitorPlaca
from .roi.detector import DetectorROI
from .roi.tipos import BoundingBox


@dataclass
class LeituraPlaca:
    """Resultado do processamento de um quadro: o que a API /deteccao devolve."""

    timestamp: float
    placa_detectada: bool               # melhor caixa acima do limiar do OCR
    bbox: BoundingBox | None            # melhor caixa do quadro (mesmo abaixo do limiar)
    texto: str | None = None            # leitura do OCR ja com a correcao de formato
    formato_valido: bool = False        # texto no padrao de placa brasileira
    recorte: object | None = None       # imagem (BGR) da placa recortada do quadro


class ReconhecedorPlaca:
    """Detecta a placa no quadro e, se a confianca passar do limiar, le o texto."""

    def __init__(self, detector: DetectorROI, leitor: LeitorPlaca, limiar_ocr: float):
        self.detector = detector
        self.leitor = leitor
        self.limiar_ocr = limiar_ocr

    def processar(self, frame) -> tuple[list[BoundingBox], LeituraPlaca]:
        boxes = self.detector.detectar(frame)
        timestamp = time.time()
        if not boxes:
            return boxes, LeituraPlaca(timestamp, placa_detectada=False, bbox=None)

        melhor = max(boxes, key=lambda box: box.score)
        if melhor.score < self.limiar_ocr:
            return boxes, LeituraPlaca(timestamp, placa_detectada=False, bbox=melhor)

        recorte = _recortar(frame, melhor)
        if recorte.size == 0:
            return boxes, LeituraPlaca(timestamp, placa_detectada=False, bbox=melhor)

        texto = corrigir_formato(self.leitor.ler(recorte) or "") or None
        return boxes, LeituraPlaca(
            timestamp,
            placa_detectada=True,
            bbox=melhor,
            texto=texto,
            formato_valido=bool(texto) and e_placa_valida(texto),
            recorte=recorte,
        )


def _recortar(frame, box: BoundingBox):
    altura, largura = frame.shape[:2]
    x1, y1 = max(0, box.x1), max(0, box.y1)
    x2, y2 = min(largura, box.x2), min(altura, box.y2)
    # copy(): o recorte e guardado como ultima leitura; sem copiar, manteria o quadro inteiro.
    return frame[y1:y2, x1:x2].copy()
