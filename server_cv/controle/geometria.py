"""Conversoes entre a imagem (pixels) e o PTZ (graus). Funcoes puras."""
from ..roi.tipos import BoundingBox
from .tipos import Correcao, ErroImagem


def erro_em_pixels(caixa: BoundingBox, largura_quadro: int, altura_quadro: int) -> ErroImagem:
    """
    Centro da caixa menos centro do quadro. x > 0: placa a direita; y > 0: placa abaixo.
    Placa cortada na borda: o centro da parte visivel ja fica deslocado para a borda,
    entao a correcao naturalmente leva a camera na direcao certa.
    """
    return ErroImagem(
        x=(caixa.x1 + caixa.x2) / 2 - largura_quadro / 2,
        y=(caixa.y1 + caixa.y2) / 2 - altura_quadro / 2,
    )


def pixels_para_graus(erro: ErroImagem, graus_por_pixel_base: float, graus_por_pixel_topo: float) -> Correcao:
    """
    Converte o erro em variacao de angulo de cada eixo. Os graus por pixel tem SINAL:
    positivo na convencao do D-pad (seta direita = base +, seta para baixo = topo +),
    ou seja, placa a direita pede base +, placa abaixo pede topo +. Se a calibracao
    mostrar um eixo invertido (a imagem do Pi e espelhada), o valor no .env e negativo.
    """
    return Correcao(delta_base=erro.x * graus_por_pixel_base, delta_topo=erro.y * graus_por_pixel_topo)


def dentro_da_area_util(caixa: BoundingBox, largura_quadro: int, altura_quadro: int, margem: float) -> bool:
    """True se a caixa inteira esta a pelo menos `margem` (fracao do quadro) de cada borda."""
    mx, my = margem * largura_quadro, margem * altura_quadro
    return (caixa.x1 >= mx and caixa.x2 <= largura_quadro - mx
            and caixa.y1 >= my and caixa.y2 <= altura_quadro - my)


def fora_da_zona_morta(erro: ErroImagem, largura_quadro: int, altura_quadro: int, zona_morta: float) -> bool:
    """True se |x| > zona_morta * largura ou |y| > zona_morta * altura (ainda precisa corrigir)."""
    return abs(erro.x) > zona_morta * largura_quadro or abs(erro.y) > zona_morta * altura_quadro
