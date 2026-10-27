import base64
from datetime import datetime

import cv2

LARGURA_RECORTE_AMPLIADO = 320


def recorte_ampliado_jpeg(leitura) -> bytes | None:
    """Recorte da placa ampliado para LARGURA_RECORTE_AMPLIADO, mantendo a proporcao, em JPEG."""
    if leitura.recorte is None:
        return None
    escala = LARGURA_RECORTE_AMPLIADO / leitura.recorte.shape[1]
    ampliado = cv2.resize(leitura.recorte, None, fx=escala, fy=escala, interpolation=cv2.INTER_CUBIC)
    ok, buffer = cv2.imencode(".jpg", ampliado)
    return buffer.tobytes() if ok else None


def leitura_para_json(leitura, limiar_ocr: float, incluir_recorte: bool = True) -> dict:
    """Formato do payload de GET /deteccao (documentado em static/openapi.yaml)."""
    bbox = leitura.bbox
    dados = {
        "placa_detectada": leitura.placa_detectada,
        "timestamp": datetime.fromtimestamp(leitura.timestamp).astimezone().isoformat(timespec="milliseconds"),
        "confianca": round(bbox.score, 4) if bbox else None,
        "limiar_confianca": limiar_ocr,
        "bbox": {"x1": bbox.x1, "y1": bbox.y1, "x2": bbox.x2, "y2": bbox.y2} if bbox else None,
        "texto": leitura.texto,
        "formato_valido": leitura.formato_valido,
    }
    if incluir_recorte:
        jpeg = recorte_ampliado_jpeg(leitura)
        dados["recorte_ampliado"] = (
            "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii") if jpeg else None
        )
    return dados
