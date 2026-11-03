"""
Frota de placas recorrentes (aba "Frota" do painel). A frota é a referência para corrigir
leituras com um caractere lido com dúvida (placas/resolucao.py).

    GET    /frota            placas cadastradas
    POST   /frota            {"placas": ["FBI5551", ...]} ou {"texto": "FBI5551\\nSFF3J20"}  (importação)
    DELETE /frota/<placa>    remove uma placa
"""
import re

from flask import Blueprint, jsonify, request

from ..erros import ErroApi
from ..serializacao import placa_frota_para_json
from ..servicos import servicos

bp = Blueprint("frota", __name__)

LIMITE_PLACAS_POR_IMPORTACAO = 5000


def _frota():
    return servicos().controle.registro.frota


@bp.get("/frota")
def listar():
    placas = _frota().listar()
    return jsonify({"total": len(placas), "placas": [placa_frota_para_json(p) for p in placas]})


@bp.post("/frota")
def importar():
    dados = request.get_json(silent=True) or {}
    if isinstance(dados.get("placas"), list):
        textos = [str(t) for t in dados["placas"]]
    elif isinstance(dados.get("texto"), str):
        # Uma placa por linha, ou separadas por vírgula ou ponto e vírgula (lista colada ou arquivo CSV/TXT).
        textos = re.split(r"[\n,;]+", dados["texto"])
    else:
        raise ErroApi("envie 'placas' (lista) ou 'texto' (uma placa por linha)")
    if len(textos) > LIMITE_PLACAS_POR_IMPORTACAO:
        raise ErroApi(f"no máximo {LIMITE_PLACAS_POR_IMPORTACAO} placas por importação")
    resultado = _frota().importar(textos)
    return jsonify({
        "adicionadas": resultado.adicionadas,
        "ja_existiam": resultado.ja_existiam,
        "invalidas": resultado.invalidas,
        "total": len(_frota().placas()),
    })


@bp.delete("/frota/<placa>")
def remover(placa):
    if not _frota().remover(placa.upper()):
        raise ErroApi(f"placa {placa} não está na frota", 404)
    return {"ok": True}
