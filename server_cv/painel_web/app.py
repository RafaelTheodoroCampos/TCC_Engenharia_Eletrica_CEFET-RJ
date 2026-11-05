"""
Ponto de entrada do HarpiLogix: conecta no Pi, carrega os modelos, inicia o
pipeline e sobe o servidor web. Rodar da raiz do repositorio:
    server_cv\\venv\\Scripts\\python.exe -m server_cv.painel_web.app
"""
import logging

from .. import config
from ..captura.video_stream import VideoStream
from ..controle.controlador_p import ControladorProporcional
from ..controle.controle_autonomo import ControleAutonomo
from ..controle.leituras import RegistroLeituras
from ..controle.modo import ArbitroModo
from ..controle.parametros import limites_ptz, parametros_do_config
from ..controle.patrulha import RotaPatrulha
from ..controle.tipos import Modo
from ..descoberta_pi import resolver_host_do_pi
from ..integracao.publicador import PublicadorLeituras, PublicadorNulo, SituacaoSistema
from ..ocr.modelos.fast_plate_ocr_global import LeitorPlacaFastPlateOCR
from ..persistencia.banco import BancoDados
from ..pipeline import PipelinePlacas
from ..ptz.cliente_ptz import ClientePTZ
from ..reconhecimento import ReconhecedorPlaca
from ..roi.modelos.yolov5_placas_terceiros import DetectorYoloV5PlacasTerceiros
from . import criar_app
from .servicos import Servicos

logger = logging.getLogger(__name__)


def montar_publicador(registro, pipeline, controle) -> PublicadorLeituras:
    """Servidor OPC UA para o Elipse E3, se habilitado. Falha ao subir nao derruba o painel."""
    if not config.OPCUA_HABILITADO:
        return PublicadorNulo()

    def situacao_sistema() -> SituacaoSistema:
        idade = pipeline.idade_ultimo_quadro()
        return SituacaoSistema(
            video_ok=idade is not None and idade < config.OPCUA_IDADE_MAXIMA_QUADRO_S,
            automatico=controle.situacao().modo_efetivo is Modo.AUTOMATICO,
        )

    try:
        from ..integracao.opcua.servidor_opcua import PublicadorOPCUA   # asyncua so e exigido se habilitado
        publicador = PublicadorOPCUA(
            registro, situacao_sistema, config.OPCUA_ENDPOINT, config.OPCUA_USUARIO, config.OPCUA_SENHA,
            config.OPCUA_CERTIFICADO, config.OPCUA_CHAVE,
        ).iniciar()
    except Exception:
        logger.exception("Integracao OPC UA desligada: o servidor nao subiu (o E3 vai alarmar pela falta de conexao)")
        return PublicadorNulo()
    registro.ouvintes.append(publicador.notificar_alteracao)
    return publicador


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
    # Historico e frota sobrevivem a reinicios (SQLite em BANCO_DADOS_CAMINHO).
    registro = RegistroLeituras(parametros.tempo_ignorar_placa_min, banco=BancoDados(config.BANCO_DADOS_CAMINHO))
    controle = ControleAutonomo(
        pipeline=pipeline,
        cliente_ptz=cliente_ptz,
        parametros=parametros,
        rota=RotaPatrulha.dos_parametros(parametros),
        controlador=ControladorProporcional(parametros),
        registro=registro,
        arbitro=ArbitroModo(parametros.tempo_retorno_automatico_s),
    ).iniciar()   # comeca em MANUAL: nao move nada ate o operador ligar o automatico
    montar_publicador(registro, pipeline, controle)

    return Servicos(
        cliente_ptz=cliente_ptz,
        pipeline=pipeline,
        limiar_ocr=config.LIMIAR_CONFIANCA_OCR,
        controle=controle,
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("asyncua").setLevel(logging.WARNING)
    criar_app(montar_servicos()).run(host="0.0.0.0", port=config.PORTA_PAINEL, threaded=True)
