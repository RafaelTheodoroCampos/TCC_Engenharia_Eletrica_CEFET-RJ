"""Parametros do controle autonomo, montados a partir do config.py (.env)."""
from dataclasses import dataclass

from .. import config
from .tipos import PontoPatrulha


@dataclass
class ParametrosControle:
    # Controlador proporcional
    kp: float
    zona_morta: float                     # fracao da largura/altura do quadro
    margem_leitura: float                 # placa a essa fracao de cada borda ja pode ser lida
    passo_maximo_graus: float             # saturacao por correcao
    graus_por_pixel_base: float
    graus_por_pixel_topo: float

    # Centralizacao
    max_correcoes: int
    tempo_maximo_centralizar_s: float
    quadros_para_perder: int              # quadros novos seguidos sem placa = placa perdida
    quadros_descarte_apos_movimento: int  # quadros ignorados depois que o servo chega ao alvo

    # Limites seguros do PTZ (a patrulha fica dentro deles)
    ptz_base_min: float
    ptz_base_max: float
    ptz_topo_min: float
    ptz_topo_max: float

    # Patrulha
    patrulha_base_min: float
    patrulha_base_max: float
    patrulha_passo_graus: float           # passo da grade na base
    patrulha_topo_min: float
    patrulha_topo_max: float
    patrulha_passo_topo_graus: float      # passo da grade no topo (distancia entre as linhas)
    patrulha_velocidade_graus_s: float    # velocidade dos deslocamentos da patrulha
    patrulha_tempo_parada_s: float
    patrulha_intervalo_s: float           # espera parada entre uma ronda e a proxima
    patrulha_pontos: tuple[PontoPatrulha, ...]  # lista manual; vazia = grade gerada

    # Leitura e registro
    votacao_leituras: int
    votacao_minimo_concordancia: int
    tempo_ignorar_placa_min: float        # alteravel pelo operador em tempo de execucao
    tempo_retorno_automatico_s: float     # sem comandos manuais por esse tempo = volta ao automatico
    # Resolucao pela frota: caractere com certeza do OCR abaixo disso conta como lido com duvida.
    frota_confianca_caractere_max: float = 0.9


def ler_pontos(texto: str) -> tuple[PontoPatrulha, ...]:
    """'base:topo;base:topo' -> pontos. Texto vazio -> nenhum ponto (usa a grade gerada)."""
    pontos = []
    for par in filter(None, (p.strip() for p in texto.split(";"))):
        base, topo = par.split(":")
        pontos.append(PontoPatrulha(float(base), float(topo)))
    return tuple(pontos)


def limites_ptz(parametros: ParametrosControle) -> dict[str, tuple[float, float]]:
    return {
        "base": (parametros.ptz_base_min, parametros.ptz_base_max),
        "topo": (parametros.ptz_topo_min, parametros.ptz_topo_max),
    }


def parametros_do_config() -> ParametrosControle:
    return ParametrosControle(
        kp=config.CONTROLE_KP,
        zona_morta=config.CONTROLE_ZONA_MORTA,
        margem_leitura=config.CONTROLE_MARGEM_LEITURA,
        passo_maximo_graus=config.CONTROLE_PASSO_MAXIMO_GRAUS,
        graus_por_pixel_base=config.GRAUS_POR_PIXEL_BASE,
        graus_por_pixel_topo=config.GRAUS_POR_PIXEL_TOPO,
        max_correcoes=config.CONTROLE_MAX_CORRECOES,
        tempo_maximo_centralizar_s=config.CONTROLE_TEMPO_MAXIMO_CENTRALIZAR_S,
        quadros_para_perder=config.CONTROLE_QUADROS_PARA_PERDER,
        quadros_descarte_apos_movimento=config.CONTROLE_QUADROS_DESCARTE_APOS_MOVIMENTO,
        ptz_base_min=config.PTZ_BASE_MIN,
        ptz_base_max=config.PTZ_BASE_MAX,
        ptz_topo_min=config.PTZ_TOPO_MIN,
        ptz_topo_max=config.PTZ_TOPO_MAX,
        patrulha_base_min=config.PATRULHA_BASE_MIN,
        patrulha_base_max=config.PATRULHA_BASE_MAX,
        patrulha_passo_graus=config.PATRULHA_PASSO_GRAUS,
        patrulha_topo_min=config.PATRULHA_TOPO_MIN,
        patrulha_topo_max=config.PATRULHA_TOPO_MAX,
        patrulha_passo_topo_graus=config.PATRULHA_PASSO_TOPO_GRAUS,
        patrulha_velocidade_graus_s=config.PATRULHA_VELOCIDADE_GRAUS_S,
        patrulha_tempo_parada_s=config.PATRULHA_TEMPO_PARADA_S,
        patrulha_intervalo_s=config.PATRULHA_INTERVALO_S,
        patrulha_pontos=ler_pontos(config.PATRULHA_PONTOS),
        votacao_leituras=config.VOTACAO_LEITURAS,
        votacao_minimo_concordancia=config.VOTACAO_MINIMO_CONCORDANCIA,
        tempo_ignorar_placa_min=config.TEMPO_IGNORAR_PLACA_MIN,
        tempo_retorno_automatico_s=config.TEMPO_RETORNO_AUTOMATICO_S,
        frota_confianca_caractere_max=config.FROTA_CONFIANCA_CARACTERE_MAX,
    )
