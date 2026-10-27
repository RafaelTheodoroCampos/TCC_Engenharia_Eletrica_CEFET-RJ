"""
Ponto de entrada do HarpiLogix: conecta no Pi, carrega os modelos, inicia o
pipeline e sobe o servidor web. Rodar da raiz do repositorio:
    server_cv\\venv\\Scripts\\python.exe -m server_cv.painel_web.app
"""
from .. import config
from ..captura.video_stream import VideoStream
from ..descoberta_pi import resolver_host_do_pi
from ..ocr.modelos.fast_plate_ocr_global import LeitorPlacaFastPlateOCR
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
    return Servicos(
        cliente_ptz=ClientePTZ(base_url_pi),
        pipeline=PipelinePlacas(video_stream, reconhecedor).iniciar(),
        limiar_ocr=config.LIMIAR_CONFIANCA_OCR,
    )


if __name__ == "__main__":
    criar_app(montar_servicos()).run(host="0.0.0.0", port=config.PORTA_PAINEL, threaded=True)
