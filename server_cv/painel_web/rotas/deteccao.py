"""Resultado do pipeline de placas: ultima leitura (JSON), recorte e video anotado."""
from flask import Blueprint, Response, jsonify, request

from ..erros import ErroApi
from ...visualizacao import recorte_ampliado_jpeg
from ..serializacao import leitura_para_json
from ..servicos import servicos

bp = Blueprint("deteccao", __name__)


def _ultima_leitura():
    leitura = servicos().pipeline.ultima_leitura
    if leitura is None:
        raise ErroApi("nenhum quadro processado ainda", 503)
    return leitura


@bp.get("/deteccao")
def deteccao():
    incluir_recorte = request.args.get("recorte", "true").lower() != "false"
    return jsonify(leitura_para_json(_ultima_leitura(), servicos().limiar_ocr, incluir_recorte))


@bp.get("/deteccao/recorte.jpg")
def deteccao_recorte():
    jpeg = recorte_ampliado_jpeg(_ultima_leitura().recorte)
    if jpeg is None:
        raise ErroApi("nenhuma placa detectada no último quadro", 404)
    return Response(jpeg, mimetype="image/jpeg")


@bp.get("/video_feed")
def video_feed():
    # O gerador continua rodando depois que a funcao retorna (fora do contexto
    # da requisicao), entao o pipeline e resolvido antes.
    pipeline = servicos().pipeline

    def mjpeg():
        for quadro in pipeline.quadros_anotados():
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + quadro + b"\r\n"

    return Response(mjpeg(), mimetype="multipart/x-mixed-replace; boundary=frame")
