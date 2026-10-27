"""
Controlador proporcional da centralizacao ("olha e move").

A cada quadro NOVO (capturado depois do ultimo movimento), uma unica correcao:
    delta = Kp * erro_px * graus_por_pixel,  limitada a +-passo_maximo_graus
e nada se o erro estiver dentro da zona morta. Sem integral (o comando ja e uma
variacao de posicao: a planta integra) e sem derivativo (amplificaria o ruido
da caixa detectada). Converge se 0 < Kp * g < 2, com g = graus/pixel real / estimado.
"""
from .parametros import ParametrosControle
from .tipos import Correcao, ErroImagem


class ControladorProporcional:

    def __init__(self, parametros: ParametrosControle):
        self.parametros = parametros

    def calcular(self, erro: ErroImagem, largura_quadro: int, altura_quadro: int) -> Correcao | None:
        """
        None se o erro esta dentro da zona morta (placa centralizada).
        Senao, a correcao proporcional de cada eixo, saturada em passo_maximo_graus.
        Um eixo dentro da zona morta recebe 0 (corrige so o que precisa).
        """
        raise NotImplementedError
