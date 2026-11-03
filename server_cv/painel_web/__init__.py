import mimetypes

from flask import Flask

from .erros import registrar_tratadores
from .rotas import controle, deteccao, frota, paginas, ptz
from .servicos import CHAVE_EXTENSAO, Servicos

# No Windows o tipo do .js vem do registro e as vezes e "text/plain", o que faz
# o navegador recusar os modulos JavaScript do painel.
mimetypes.add_type("text/javascript", ".js")


def criar_app(servicos: Servicos) -> Flask:
    """Monta o servidor web. Nao conecta em nada: as dependencias chegam prontas."""
    app = Flask(__name__)
    # Mantem os campos do JSON na ordem da especificacao (static/openapi.yaml).
    app.json.sort_keys = False
    app.extensions[CHAVE_EXTENSAO] = servicos

    registrar_tratadores(app)
    for modulo in (paginas, ptz, deteccao, controle, frota):
        app.register_blueprint(modulo.bp)
    return app
