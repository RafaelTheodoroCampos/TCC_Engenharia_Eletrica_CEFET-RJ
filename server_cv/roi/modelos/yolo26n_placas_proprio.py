from pathlib import Path

from ultralytics import YOLO

from ..detector import DetectorROI
from ..tipos import BoundingBox

# Pesos do fine-tuning feito no Kaggle (ver treinamento/). models/ nao e
# versionado - o best.pt precisa ser copiado manualmente pra ca.
# v2: RodoSol-ALPR + placas do Open Images. O v1 (yolo26n_placas_kaggle, so
# RodoSol) nao detectava placa grande no quadro.
CAMINHO_MODELO_PADRAO = (
    Path(__file__).resolve().parents[3] / "models" / "yolo26n_placas_v2" / "weights" / "best.pt"
)


class DetectorYolo26nPlacasProprio(DetectorROI):

    def __init__(self, caminho_modelo=CAMINHO_MODELO_PADRAO, confianca_minima=0.4):
        self.modelo = YOLO(str(caminho_modelo))
        self.confianca_minima = confianca_minima

    def detectar(self, frame) -> list[BoundingBox]:
        resultado = self.modelo.predict(frame, conf=self.confianca_minima, verbose=False)[0]

        boxes = []
        for coords, score, classe_id in zip(
            resultado.boxes.xyxy.tolist(),
            resultado.boxes.conf.tolist(),
            resultado.boxes.cls.tolist(),
        ):
            x1, y1, x2, y2 = map(int, coords)
            nome_classe = resultado.names[int(classe_id)]
            boxes.append(BoundingBox(x1, y1, x2, y2, float(score), nome_classe))
        return boxes
