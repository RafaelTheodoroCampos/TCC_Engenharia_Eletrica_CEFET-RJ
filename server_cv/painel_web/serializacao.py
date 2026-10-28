"""Objetos do sistema -> JSON da API (formatos documentados em static/openapi.yaml)."""
import base64
from datetime import datetime

import cv2

LARGURA_RECORTE_AMPLIADO = 320


def _horario(instante: float) -> str:
    return datetime.fromtimestamp(instante).astimezone().isoformat(timespec="milliseconds")


def _ponto(ponto) -> dict | None:
    return {"base": ponto.base, "topo": ponto.topo} if ponto else None


def recorte_ampliado_jpeg(leitura) -> bytes | None:
    """Recorte da placa ampliado para LARGURA_RECORTE_AMPLIADO, mantendo a proporcao, em JPEG."""
    if leitura.recorte is None:
        return None
    escala = LARGURA_RECORTE_AMPLIADO / leitura.recorte.shape[1]
    ampliado = cv2.resize(leitura.recorte, None, fx=escala, fy=escala, interpolation=cv2.INTER_CUBIC)
    ok, buffer = cv2.imencode(".jpg", ampliado)
    return buffer.tobytes() if ok else None


def leitura_para_json(leitura, limiar_ocr: float, incluir_recorte: bool = True) -> dict:
    """LeituraPlaca -> GET /deteccao."""
    bbox = leitura.bbox
    dados = {
        "placa_detectada": leitura.placa_detectada,
        "timestamp": _horario(leitura.timestamp),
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


def confirmada_para_json(confirmada) -> dict:
    """LeituraConfirmada -> campo ultima_confirmada de GET /controle (e base de cada item de /leituras)."""
    return {
        "placa": confirmada.placa,
        "horario": _horario(confirmada.horario),
        "confianca": round(confirmada.confianca, 4) if confirmada.confianca is not None else None,
        "votos": confirmada.votos,
        "total_leituras": confirmada.total_leituras,
        "posicao": _ponto(confirmada.posicao),
        "leituras": list(confirmada.leituras),
    }


def registro_para_json(registro, url_imagem: str | None) -> dict:
    """RegistroPlaca -> item de GET /leituras: a leitura, a validacao do operador e a imagem."""
    return {
        "id": registro.id,
        **confirmada_para_json(registro.leitura),
        "validacao": registro.validacao,
        "imagem_url": url_imagem,
    }


def situacao_para_json(situacao) -> dict:
    """SituacaoControle -> GET /controle."""
    restante = situacao.segundos_para_retorno
    return {
        "modo_escolhido": situacao.modo_escolhido.value,
        "modo_efetivo": situacao.modo_efetivo.value,
        "estado": situacao.estado.value,
        "segundos_para_retorno": round(restante, 1) if restante is not None else None,
        "segundos_para_proxima_ronda": (
            round(situacao.segundos_para_proxima_ronda, 1) if situacao.segundos_para_proxima_ronda is not None else None
        ),
        "posicao_alvo": _ponto(situacao.posicao_alvo),
        "ultima_confirmada": confirmada_para_json(situacao.ultima_confirmada) if situacao.ultima_confirmada else None,
        "tempo_ignorar_placa_min": situacao.tempo_ignorar_placa_min,
    }
