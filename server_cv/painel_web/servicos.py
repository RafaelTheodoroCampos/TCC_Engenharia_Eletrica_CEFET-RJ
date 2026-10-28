from dataclasses import dataclass

from flask import current_app

CHAVE_EXTENSAO = "harpilogix"


@dataclass
class Servicos:
    """Dependencias das rotas, injetadas em criar_app (nos testes, versoes falsas)."""

    cliente_ptz: object      # ClientePTZ: mover, mover_relativo, status
    pipeline: object         # PipelinePlacas: ultima_leitura, quadros_anotados
    limiar_ocr: float
    controle: object         # ControleAutonomo: situacao, escolher_modo, comando_manual...


def servicos() -> Servicos:
    return current_app.extensions[CHAVE_EXTENSAO]
