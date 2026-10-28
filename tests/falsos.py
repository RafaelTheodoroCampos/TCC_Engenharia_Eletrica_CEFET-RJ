"""Versoes falsas das dependencias do servidor web: os testes rodam sem o Pi e sem modelos."""
import numpy as np
import requests

from server_cv.controle.controlador_p import ControladorProporcional
from server_cv.controle.controle_autonomo import ControleAutonomo
from server_cv.controle.leituras import RegistroLeituras
from server_cv.controle.modo import ArbitroModo
from server_cv.controle.patrulha import RotaPatrulha
from server_cv.painel_web import criar_app
from server_cv.painel_web.servicos import Servicos
from server_cv.reconhecimento import LeituraPlaca
from server_cv.roi.tipos import BoundingBox

LIMIAR_OCR = 0.5


class ClientePTZFalso:
    def __init__(self, pi_ligado=True):
        self.pi_ligado = pi_ligado
        self.chamadas = []

    def _registrar(self, *chamada):
        if not self.pi_ligado:
            raise requests.ConnectionError("Pi desligado")
        self.chamadas.append(chamada)
        return {"ok": True}

    def mover(self, eixo, angulo):
        return self._registrar("mover", eixo, angulo)

    def mover_relativo(self, eixo, delta):
        return self._registrar("mover_relativo", eixo, delta)

    def status(self):
        self._registrar("status")
        return {"base": {"atual": 90, "alvo": 90}, "topo": {"atual": 45, "alvo": 60}}


class PipelineFalso:
    def __init__(self, ultima_leitura=None):
        self.ultima_leitura = ultima_leitura

    def quadros_anotados(self):
        yield b"\xff\xd8jpeg-falso\xff\xd9"


def leitura_com_placa():
    caixa = BoundingBox(100, 200, 300, 260, 0.87, "license_plate")
    recorte = np.full((60, 200, 3), 255, dtype=np.uint8)
    return LeituraPlaca(1767000000.0, True, caixa, texto="LSN4I49", formato_valido=True, recorte=recorte)


def leitura_sem_placa():
    return LeituraPlaca(1767000000.0, False, None)


def criar_controle(cliente_ptz, pipeline, relogio=None):
    """ControleAutonomo real (thread nao iniciada) sobre as dependencias falsas."""
    from tests.test_controle_puro import PARAMETROS   # evita import circular no carregamento
    relogio = relogio or (lambda: 1_000_000.0)
    return ControleAutonomo(
        pipeline=pipeline,
        cliente_ptz=cliente_ptz,
        parametros=PARAMETROS,
        rota=RotaPatrulha.dos_parametros(PARAMETROS),
        controlador=ControladorProporcional(PARAMETROS),
        registro=RegistroLeituras(PARAMETROS.tempo_ignorar_placa_min),
        arbitro=ArbitroModo(PARAMETROS.tempo_retorno_automatico_s),
        relogio=relogio,
        dormir=lambda _s: None,
    )


def criar_cliente_teste(cliente_ptz=None, pipeline=None, relogio=None):
    cliente_ptz = cliente_ptz or ClientePTZFalso()
    pipeline = pipeline or PipelineFalso()
    servicos = Servicos(
        cliente_ptz=cliente_ptz,
        pipeline=pipeline,
        limiar_ocr=LIMIAR_OCR,
        controle=criar_controle(cliente_ptz, pipeline, relogio),
    )
    app = criar_app(servicos)
    app.testing = True
    return app, servicos, app.test_client()
