import contextlib

import torch
import yolov5

from ..detector import DetectorROI
from ..tipos import BoundingBox

# Modelo de terceiros (Hugging Face, keremberke/yolov5n-license-plate), mantido
# como referencia de comparacao com o modelo proprio.


@contextlib.contextmanager
def _torch_load_sem_weights_only():
    """
    O checkpoint do yolov5 e do formato antigo (modelo completo serializado via
    pickle) e o torch>=2.6 mudou o padrao de torch.load para weights_only=True,
    o que quebra o carregamento. Fonte conhecida e confiavel, entao liberamos
    weights_only=False so durante o carregamento desse modelo.
    """
    torch_load_original = torch.load

    def torch_load_permissivo(*args, **kwargs):
        kwargs.setdefault("weights_only", False)
        return torch_load_original(*args, **kwargs)

    torch.load = torch_load_permissivo
    try:
        yield
    finally:
        torch.load = torch_load_original


class DetectorYoloV5PlacasTerceiros(DetectorROI):

    def __init__(self, confianca_minima=0.4):
        with _torch_load_sem_weights_only():
            self.modelo = yolov5.load("keremberke/yolov5n-license-plate")
        self.modelo.conf = confianca_minima

    def detectar(self, frame) -> list[BoundingBox]:
        resultado = self.modelo(frame)
        deteccoes = resultado.pred[0]

        boxes = []
        for *coords, score, classe_id in deteccoes.tolist():
            x1, y1, x2, y2 = map(int, coords)
            nome_classe = resultado.names[int(classe_id)]
            boxes.append(BoundingBox(x1, y1, x2, y2, float(score), nome_classe))
        return boxes
