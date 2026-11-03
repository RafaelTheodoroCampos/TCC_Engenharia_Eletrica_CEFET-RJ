"""
Controle autonomo do PTZ e historico de placas pela API.

    GET  /controle                      situacao: modo escolhido/efetivo, estado, contagens
                                        regressivas, posicao alvo, ultima confirmada, tempo
                                        para ignorar placa ja lida
    POST /controle/modo                 {"modo": "automatico" | "manual"}  (botao do painel)
    POST /controle/tempo-ignorar        {"minutos": X}
    GET  /leituras?limite=5             placas confirmadas (mais recentes primeiro) e o resumo
                                        da validacao do operador (futura ponte para o CLP)
    GET  /leituras/<id>/imagem.jpg      "print" da deteccao no momento da confirmacao
    POST /leituras/<id>/validacao       {"correta": true | false | null, "placa_correta": "..."}
                                        (o operador avalia se o modelo acertou; null desfaz; ao
                                        marcar false pode digitar a placa certa). A validação
                                        alimenta a frota de placas recorrentes (rotas/frota.py)

As rotas manuais do D-pad (rotas/ptz.py) chamam controle.comando_manual(), que pausa o
automatico por TEMPO_RETORNO_AUTOMATICO_S.
"""
from flask import Blueprint, Response, jsonify, request, url_for

from ...controle.tipos import Modo
from ...ocr.formato_placa import normalizar_digitada
from ..erros import ErroApi
from ..serializacao import registro_para_json, situacao_para_json
from ..servicos import servicos

bp = Blueprint("controle", __name__)

LIMITE_MAXIMO_LEITURAS = 100


def _situacao():
    return jsonify(situacao_para_json(servicos().controle.situacao()))


def _registro_json(registro):
    url = url_for("controle.imagem_leitura", id_registro=registro.id) if registro.leitura.imagem_jpeg else None
    return registro_para_json(registro, url)


def _registro_ou_404(id_registro):
    registro = servicos().controle.registro.obter(id_registro)
    if registro is None:
        raise ErroApi(f"leitura {id_registro} não encontrada", 404)
    return registro


@bp.get("/controle")
def situacao():
    return _situacao()


@bp.post("/controle/modo")
def escolher_modo():
    dados = request.get_json(silent=True) or {}
    if dados.get("modo") not in {m.value for m in Modo}:
        raise ErroApi("campo 'modo' deve ser automatico ou manual")
    servicos().controle.escolher_modo(Modo(dados["modo"]))
    return _situacao()


@bp.post("/controle/tempo-ignorar")
def definir_tempo_ignorar():
    dados = request.get_json(silent=True) or {}
    try:
        minutos = float(dados["minutos"])
    except (KeyError, TypeError, ValueError):
        raise ErroApi("campo 'minutos' ausente ou não numérico")
    if minutos < 0:
        raise ErroApi("campo 'minutos' não pode ser negativo")
    servicos().controle.definir_tempo_ignorar(minutos)
    return _situacao()


@bp.get("/leituras")
def leituras():
    limite = request.args.get("limite", 20, type=int)
    if not 1 <= limite <= LIMITE_MAXIMO_LEITURAS:
        raise ErroApi(f"'limite' deve estar entre 1 e {LIMITE_MAXIMO_LEITURAS}")
    registro = servicos().controle.registro
    validadas, acertos = registro.resumo_validacao()
    return jsonify({
        "leituras": [_registro_json(r) for r in registro.historico(limite)],
        "resumo": {"validadas": validadas, "acertos": acertos},
    })


@bp.get("/leituras/<int:id_registro>/imagem.jpg")
def imagem_leitura(id_registro):
    jpeg = _registro_ou_404(id_registro).leitura.imagem_jpeg
    if jpeg is None:
        raise ErroApi(f"leitura {id_registro} não tem imagem", 404)
    return Response(jpeg, mimetype="image/jpeg")


@bp.post("/leituras/<int:id_registro>/validacao")
def validar_leitura(id_registro):
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict) or "correta" not in dados or dados["correta"] not in (True, False, None):
        raise ErroApi("campo 'correta' deve ser true, false ou null")
    placa_correta = dados.get("placa_correta")
    if placa_correta:
        if dados["correta"] is not False:
            raise ErroApi("'placa_correta' só vale quando 'correta' é false")
        placa_correta = normalizar_digitada(placa_correta)
        if placa_correta is None:
            raise ErroApi("'placa_correta' não é uma placa válida (ex.: ABC1234 ou ABC1D23)")
    _registro_ou_404(id_registro)
    registro = servicos().controle.registro.validar(id_registro, dados["correta"], placa_correta or None)
    return jsonify(_registro_json(registro))
