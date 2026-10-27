from flask import Flask, request, jsonify, render_template, Response, url_for

from .. import config
from ..captura.video_stream import VideoStream
from ..descoberta_pi import resolver_host_do_pi
from ..ocr.modelos.fast_plate_ocr_global import LeitorPlacaFastPlateOCR
from ..ptz.cliente_ptz import ClientePTZ
from ..reconhecimento import ReconhecedorPlaca
from ..roi.modelos.yolov5_placas_terceiros import DetectorYoloV5PlacasTerceiros
from .deteccao_stream import iniciar_stream_anotado, gerar_mjpeg
from .serializacao import leitura_para_json, recorte_ampliado_jpeg

app = Flask(__name__)
# Mantem os campos do JSON na ordem da especificacao (static/openapi.yaml), nao em ordem alfabetica.
app.json.sort_keys = False

_host_pi = resolver_host_do_pi(config.PI_HOST, config.PI_PORT)
_base_url_pi = f"http://{_host_pi}:{config.PI_PORT}"

cliente_ptz = ClientePTZ(_base_url_pi)

_video_stream = VideoStream(f"{_base_url_pi}/video_feed")
_video_stream.abrir()

_reconhecedor = ReconhecedorPlaca(
    # Modelo de terceiros: melhor F1 na validacao imparcial (ver avaliacao/ e 008_Resultados_Validacao).
    detector=DetectorYoloV5PlacasTerceiros(confianca_minima=config.CONFIANCA_MINIMA_DETECCAO),
    leitor=LeitorPlacaFastPlateOCR(),
    limiar_ocr=config.LIMIAR_CONFIANCA_OCR,
)
_saida_anotada = iniciar_stream_anotado(_video_stream, _reconhecedor)


def _extrair_valor(chave):

    dados = request.get_json(silent=True)

    if not dados or chave not in dados:
        return None, (jsonify({"ok": False, "erro": f"campo '{chave}' ausente"}), 400)

    try:
        return float(dados[chave]), None
    except (TypeError, ValueError):
        return None, (jsonify({"ok": False, "erro": f"campo '{chave}' deve ser numérico"}), 400)


@app.get("/")
def index():

    return render_template("index.html")


@app.post("/base")
def base():

    angulo, erro = _extrair_valor("angulo")
    if erro:
        return erro

    cliente_ptz.mover_base(angulo)

    return {"ok": True}


@app.post("/base/relativo")
def base_relativo():

    delta, erro = _extrair_valor("delta")
    if erro:
        return erro

    cliente_ptz.mover_base_relativo(delta)

    return {"ok": True}


@app.post("/topo")
def topo():

    angulo, erro = _extrair_valor("angulo")
    if erro:
        return erro

    cliente_ptz.mover_topo(angulo)

    return {"ok": True}


@app.post("/topo/relativo")
def topo_relativo():

    delta, erro = _extrair_valor("delta")
    if erro:
        return erro

    cliente_ptz.mover_topo_relativo(delta)

    return {"ok": True}


@app.get("/status")
def status():

    return jsonify(cliente_ptz.status())


@app.get("/deteccao")
def deteccao():

    leitura = _saida_anotada.ultima_leitura
    if leitura is None:
        return jsonify({"ok": False, "erro": "nenhum quadro processado ainda"}), 503

    incluir_recorte = request.args.get("recorte", "true").lower() != "false"
    return jsonify(leitura_para_json(leitura, config.LIMIAR_CONFIANCA_OCR, incluir_recorte))


@app.get("/deteccao/recorte.jpg")
def deteccao_recorte():

    leitura = _saida_anotada.ultima_leitura
    jpeg = recorte_ampliado_jpeg(leitura) if leitura else None
    if jpeg is None:
        return jsonify({"ok": False, "erro": "nenhuma placa detectada no ultimo quadro"}), 404

    return Response(jpeg, mimetype="image/jpeg")


@app.get("/docs")
def docs():

    return render_template("swagger.html", url_especificacao=url_for("static", filename="openapi.yaml"))


@app.get("/video_feed")
def video_feed():

    return Response(
        gerar_mjpeg(_saida_anotada),
        mimetype="multipart/x-mixed-replace; boundary=frame"
    )


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5001,
        threaded=True
    )
