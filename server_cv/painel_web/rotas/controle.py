"""
Controle autonomo do PTZ pela API.

    GET  /controle                  situacao: modo escolhido/efetivo, estado, segundos para
                                    o retorno automatico, posicao alvo, ultima confirmada,
                                    tempo para ignorar placa ja lida
    POST /controle/modo             {"modo": "automatico" | "manual"}  (botao do painel)
    POST /controle/tempo-ignorar    {"minutos": X}  (por quanto tempo uma placa confirmada
                                    e ignorada)
    GET  /leituras?limite=20        placas confirmadas (futura ponte para o CLP)

As rotas manuais do D-pad (rotas/ptz.py) chamam controle.comando_manual(), que pausa o
automatico por TEMPO_RETORNO_AUTOMATICO_S.
"""
from flask import Blueprint, jsonify, request

from ...controle.tipos import Modo
from ..erros import ErroApi
from ..serializacao import confirmada_para_json, situacao_para_json
from ..servicos import servicos

bp = Blueprint("controle", __name__)

LIMITE_MAXIMO_LEITURAS = 100


def _situacao():
    return jsonify(situacao_para_json(servicos().controle.situacao()))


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
    return jsonify([confirmada_para_json(c) for c in servicos().controle.historico(limite)])
