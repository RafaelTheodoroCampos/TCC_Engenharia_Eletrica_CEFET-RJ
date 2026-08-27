import os

from flask import Flask, request, jsonify, render_template, Response


from servo_controller import (
    mover_base,
    mover_base_relativo,
    mover_topo,
    mover_topo_relativo,
    get_posicoes
)
from camera_stream import iniciar_camera, gerar_mjpeg

app = Flask(__name__)

# app.run() usa use_reloader=True: com o reloader ativo, este arquivo é
# executado duas vezes (processo monitor + processo real). A câmera é um
# recurso exclusivo (diferente do PCA9685), então só pode ser aberta uma
# vez - por isso a inicialização só roda no processo real (WERKZEUG_RUN_MAIN)
# ou quando o reloader nem está em uso (ex.: execução manual/testes).
RELOADER_ATIVO = True  # mantido em sincronia com use_reloader= no app.run() abaixo

if not RELOADER_ATIVO or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
    iniciar_camera()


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

    mover_base(angulo)

    return {"ok": True}


@app.post("/base/relativo")
def base_relativo():

    delta, erro = _extrair_valor("delta")
    if erro:
        return erro

    mover_base_relativo(delta)

    return {"ok": True}


@app.post("/topo")
def topo():

    angulo, erro = _extrair_valor("angulo")
    if erro:
        return erro

    mover_topo(angulo)

    return {"ok": True}


@app.post("/topo/relativo")
def topo_relativo():

    delta, erro = _extrair_valor("delta")
    if erro:
        return erro

    mover_topo_relativo(delta)

    return {"ok": True}


@app.get("/status")
def status():

    return jsonify(get_posicoes())


@app.get("/video_feed")
def video_feed():

    return Response(
        gerar_mjpeg(),
        mimetype="multipart/x-mixed-replace; boundary=frame"
    )


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        use_reloader=True,
        threaded=True
    )
