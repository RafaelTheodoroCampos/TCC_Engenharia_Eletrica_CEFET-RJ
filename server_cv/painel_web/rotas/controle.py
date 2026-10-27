"""
Controle autonomo do PTZ pela API. ESTRUTURA (fase 1): ainda nao registrado em
criar_app; entra junto com a documentacao no openapi.yaml (fase 5).

Contrato previsto:
    GET  /controle                  situacao: modo escolhido/efetivo, estado, segundos para
                                    o retorno automatico, posicao alvo, ultima confirmada,
                                    tempo para ignorar placa ja lida
    POST /controle/modo             {"modo": "automatico" | "manual"}  (botao do painel)
    POST /controle/tempo-ignorar    {"minutos": X}  (operador define por quanto tempo uma
                                    placa confirmada e ignorada)
    GET  /leituras?limite=20        placas confirmadas (futura ponte para o CLP)

As rotas manuais do D-pad (rotas/ptz.py) passam a chamar controle.comando_manual(),
que pausa o automatico por TEMPO_RETORNO_AUTOMATICO_S.
"""
from flask import Blueprint

bp = Blueprint("controle", __name__)


@bp.get("/controle")
def situacao():
    raise NotImplementedError


@bp.post("/controle/modo")
def escolher_modo():
    raise NotImplementedError


@bp.post("/controle/tempo-ignorar")
def definir_tempo_ignorar():
    raise NotImplementedError


@bp.get("/leituras")
def leituras():
    raise NotImplementedError
