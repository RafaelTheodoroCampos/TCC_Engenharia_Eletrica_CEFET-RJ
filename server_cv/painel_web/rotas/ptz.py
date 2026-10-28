"""
Movimentacao manual do PTZ (D-pad): repassa os comandos para a API do Raspberry Pi
(mesmo contrato) e avisa o controle autonomo, que pausa o automatico.
"""
from flask import Blueprint, jsonify, request

from ...ptz.cliente_ptz import EIXOS
from ..erros import ErroApi
from ..servicos import servicos

bp = Blueprint("ptz", __name__)

# Rotas /base, /topo, /base/relativo e /topo/relativo, numa definicao so.
EIXO = f"<any({', '.join(EIXOS)}):eixo>"


def _ler_numero(campo: str) -> float:
    dados = request.get_json(silent=True)
    if not dados or campo not in dados:
        raise ErroApi(f"campo '{campo}' ausente")
    try:
        return float(dados[campo])
    except (TypeError, ValueError):
        raise ErroApi(f"campo '{campo}' deve ser numérico")


@bp.post(f"/{EIXO}")
def mover(eixo):
    angulo = _ler_numero("angulo")
    servicos().controle.comando_manual()
    servicos().cliente_ptz.mover(eixo, angulo)
    return {"ok": True}


@bp.post(f"/{EIXO}/relativo")
def mover_relativo(eixo):
    delta = _ler_numero("delta")
    servicos().controle.comando_manual()
    servicos().cliente_ptz.mover_relativo(eixo, delta)
    return {"ok": True}


@bp.get("/status")
def status():
    return jsonify(servicos().cliente_ptz.status())
