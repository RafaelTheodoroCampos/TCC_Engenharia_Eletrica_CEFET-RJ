"""
Ponto de entrada do HarpiLogix: conecta no Pi, carrega os modelos, inicia o
pipeline e sobe o servidor web. Rodar da raiz do repositorio:
    server_cv\\venv\\Scripts\\python.exe -m server_cv.painel_web.app
"""
from .. import config
from ..captura.video_stream import VideoStream
from ..controle.controlador_p import ControladorProporcional
from ..controle.controle_autonomo import ControleAutonomo
from ..controle.leituras import RegistroLeituras
from ..controle.modo import ArbitroModo
from ..controle.parametros import limites_ptz, parametros_do_config
from ..controle.patrulha import RotaPatrulha
from ..descoberta_pi import resolver_host_do_pi
from ..ocr.modelos.fast_plate_ocr_global import LeitorPlacaFastPlateOCR
from ..persistencia.banco import BancoDados
from ..pipeline import PipelinePlacas
from ..ptz.cliente_ptz import ClientePTZ
from ..reconhecimento import ReconhecedorPlaca
from ..roi.modelos.yolov5_placas_terceiros import DetectorYoloV5PlacasTerceiros
from . import criar_app
from .servicos import Servicos


def montar_servicos() -> Servicos:
    host_pi = resolver_host_do_pi(config.PI_HOST, config.PI_PORT)
    base_url_pi = f"http://{host_pi}:{config.PI_PORT}"

    video_stream = VideoStream(f"{base_url_pi}/video_feed")
    video_stream.abrir()

    reconhecedor = ReconhecedorPlaca(
        # Modelo de terceiros: melhor F1 na validacao imparcial (ver avaliacao/ e 008_Resultados_Validacao).
        detector=DetectorYoloV5PlacasTerceiros(confianca_minima=config.CONFIANCA_MINIMA_DETECCAO),
        leitor=LeitorPlacaFastPlateOCR(),
        limiar_ocr=config.LIMIAR_CONFIANCA_OCR,
    )
    parametros = parametros_do_config()
    # Limites seguros aplicados a todo movimento (patrulha, centralizacao e D-pad).
    cliente_ptz = ClientePTZ(base_url_pi, limites=limites_ptz(parametros))
    pipeline = PipelinePlacas(video_stream, reconhecedor).iniciar()
    controle = ControleAutonomo(
        pipeline=pipeline,
        cliente_ptz=cliente_ptz,
        parametros=parametros,
        rota=RotaPatrulha.dos_parametros(parametros),
        controlador=ControladorProporcional(parametros),
        # Histórico e frota sobrevivem a reinícios (SQLite em BANCO_DADOS_CAMINHO).
        registro=RegistroLeituras(parametros.tempo_ignorar_placa_min, banco=BancoDados(config.BANCO_DADOS_CAMINHO)),
        arbitro=ArbitroModo(parametros.tempo_retorno_automatico_s),
    ).iniciar()   # comeca em MANUAL: nao move nada ate o operador ligar o automatico

    return Servicos(
        cliente_ptz=cliente_ptz,
        pipeline=pipeline,
        limiar_ocr=config.LIMIAR_CONFIANCA_OCR,
        controle=controle,
    )


if __name__ == "__main__":
    criar_app(montar_servicos()).run(host="0.0.0.0", port=config.PORTA_PAINEL, threaded=True)
