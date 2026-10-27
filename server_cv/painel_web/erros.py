import requests
from flask import jsonify


class ErroApi(Exception):
    """Erro esperado da API: vira {"ok": false, "erro": ...} com o status HTTP indicado."""

    def __init__(self, mensagem: str, status: int = 400):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.status = status


def _resposta_erro(mensagem, status):
    return jsonify({"ok": False, "erro": mensagem}), status


def registrar_tratadores(app):
    @app.errorhandler(ErroApi)
    def erro_api(erro: ErroApi):
        return _resposta_erro(erro.mensagem, erro.status)

    # Pi desligado, fora da rede ou lento: a API responde JSON em vez de uma
    # pagina HTML de erro 500, que o painel nao conseguiria interpretar.
    @app.errorhandler(requests.RequestException)
    def pi_indisponivel(_erro):
        return _resposta_erro("Raspberry Pi indisponível", 502)
