import torch
import yolov5

from ..detector import DetectorROI
from ..tipos import BoundingBox

# checkpoint do yolov5 (formato antigo, modelo completo serializado via pickle) -
# o torch>=2.6 mudou o padrao de torch.load para weights_only=True por seguranca,
# o que quebra o carregamento desse formato legado. Fonte conhecida e confiavel
# (Hugging Face, keremberke/yolov5n-license-plate), entao usamos weights_only=False
# especificamente para esse carregamento.
_torch_load_original = torch.load


def _torch_load_permissivo(*args, **kwargs):
    kwargs.setdefault("weights_only", False)
    return _torch_load_original(*args, **kwargs)


torch.load = _torch_load_permissivo


class DetectorYoloV5PlacasTerceiros(DetectorROI):

    def __init__(self, confianca_minima=0.4):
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
