import dataclasses
import time
from dataclasses import dataclass

from .ocr.formato_placa import corrigir_formato, e_placa_valida
from .ocr.leitor_placa import LeitorPlaca
from .roi.detector import DetectorROI
from .roi.tipos import BoundingBox

# Placas lidas por quadro (as de maior confianca). Duas carretas lado a lado ja cabem; o
# limite so evita que um quadro cheio de falsos positivos multiplique o tempo de OCR.
MAX_PLACAS_POR_QUADRO = 4


@dataclass
class LeituraPlaca:
    """
    Resultado do processamento de um quadro: o que a API /deteccao devolve. Os campos de
    cima sao da melhor caixa; `placas` traz todas as do quadro (a melhor primeiro), para o
    controle poder seguir uma placa que nao e a de maior confianca.
    """

    timestamp: float
    placa_detectada: bool               # melhor caixa acima do limiar do OCR
    bbox: BoundingBox | None            # melhor caixa do quadro (mesmo abaixo do limiar)
    texto: str | None = None            # leitura do OCR ja com a correcao de formato
    formato_valido: bool = False        # texto no padrao de placa brasileira
    recorte: object | None = None       # imagem (BGR) da placa recortada do quadro
    placas: tuple["LeituraPlaca", ...] = ()   # todas as placas do quadro, a melhor primeiro
    confiancas: tuple[float, ...] | None = None   # certeza do OCR em cada caractere de `texto`


class ReconhecedorPlaca:
    """Detecta as placas do quadro e le o texto das que passam do limiar de confianca."""

    def __init__(self, detector: DetectorROI, leitor: LeitorPlaca, limiar_ocr: float):
        self.detector = detector
        self.leitor = leitor
        self.limiar_ocr = limiar_ocr

    def processar(self, frame) -> tuple[list[BoundingBox], LeituraPlaca]:
        boxes = self.detector.detectar(frame)
        timestamp = time.time()
        melhores = sorted(boxes, key=lambda box: box.score, reverse=True)[:MAX_PLACAS_POR_QUADRO]
        placas = tuple(self._ler(frame, box, timestamp) for box in melhores)
        if not placas:
            return boxes, LeituraPlaca(timestamp, placa_detectada=False, bbox=None)
        return boxes, dataclasses.replace(placas[0], placas=placas)

    def _ler(self, frame, box: BoundingBox, timestamp: float) -> LeituraPlaca:
        if box.score < self.limiar_ocr:
            return LeituraPlaca(timestamp, placa_detectada=False, bbox=box)
        recorte = _recortar(frame, box)
        if recorte.size == 0:
            return LeituraPlaca(timestamp, placa_detectada=False, bbox=box)
        ler_com_confianca = getattr(self.leitor, "ler_com_confianca", None)
        bruto, confiancas = ler_com_confianca(recorte) if ler_com_confianca else (self.leitor.ler(recorte), None)
        # A correção de formato só troca caracteres no lugar: a certeza de cada posição continua valendo.
        texto = corrigir_formato(bruto or "") or None
        return LeituraPlaca(
            timestamp,
            placa_detectada=True,
            bbox=box,
            texto=texto,
            formato_valido=bool(texto) and e_placa_valida(texto),
            recorte=recorte,
            confiancas=confiancas if texto and confiancas and len(confiancas) == len(texto) else None,
        )


def _recortar(frame, box: BoundingBox):
    altura, largura = frame.shape[:2]
    x1, y1 = max(0, box.x1), max(0, box.y1)
    x2, y2 = min(largura, box.x2), min(altura, box.y2)
    # copy(): o recorte e guardado como ultima leitura; sem copiar, manteria o quadro inteiro.
    return frame[y1:y2, x1:x2].copy()
