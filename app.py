from flask import Flask, request, jsonify, render_template


from servo_controller import (
    mover_base,
    mover_base_relativo,
    mover_topo,
    mover_topo_relativo,
    get_posicoes
)

app = Flask(__name__)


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


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        use_reloader=True
    )
