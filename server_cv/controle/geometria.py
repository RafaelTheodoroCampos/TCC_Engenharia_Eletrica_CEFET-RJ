"""Conversoes entre a imagem (pixels) e o PTZ (graus). Funcoes puras."""
from ..roi.tipos import BoundingBox
from .tipos import Correcao, ErroImagem


def erro_em_pixels(caixa: BoundingBox, largura_quadro: int, altura_quadro: int) -> ErroImagem:
    """
    Centro da caixa menos centro do quadro. x > 0: placa a direita; y > 0: placa abaixo.
    Placa cortada na borda: o centro da parte visivel ja fica deslocado para a borda,
    entao a correcao naturalmente leva a camera na direcao certa.
    """
    raise NotImplementedError


def pixels_para_graus(erro: ErroImagem, graus_por_pixel_base: float, graus_por_pixel_topo: float) -> Correcao:
    """
    Converte o erro em variacao de angulo de cada eixo, ja com o sinal do PTZ
    (a convencao de sinal de cada eixo e confirmada na calibracao: no painel,
    "topo para cima" e delta negativo).
    """
    raise NotImplementedError


def fora_da_zona_morta(erro: ErroImagem, largura_quadro: int, altura_quadro: int, zona_morta: float) -> bool:
    """True se |x| > zona_morta * largura ou |y| > zona_morta * altura (ainda precisa corrigir)."""
    raise NotImplementedError
