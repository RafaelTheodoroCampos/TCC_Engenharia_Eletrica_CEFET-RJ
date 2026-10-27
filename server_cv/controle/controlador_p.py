"""
Controlador proporcional da centralizacao ("olha e move").

A cada quadro NOVO (capturado depois do ultimo movimento), uma unica correcao:
    delta = Kp * erro_px * graus_por_pixel,  limitada a +-passo_maximo_graus
e nada se o erro estiver dentro da zona morta. Sem integral (o comando ja e uma
variacao de posicao: a planta integra) e sem derivativo (amplificaria o ruido
da caixa detectada).

Estabilidade: cada correcao leva o erro a erro * (1 - Kp * g), com
g = graus/pixel estimado (.env) / graus/pixel real. Converge se 0 < Kp * g < 2:
superestimar os graus/pixel e o caso perigoso (com Kp = 0,7, ate ~2,8x ainda
converge); subestimar so deixa a centralizacao mais lenta.
"""
from .geometria import fora_da_zona_morta, pixels_para_graus
from .parametros import ParametrosControle
from .tipos import Correcao, ErroImagem


def _saturar(valor: float, limite: float) -> float:
    return max(-limite, min(limite, valor))


class ControladorProporcional:

    def __init__(self, parametros: ParametrosControle):
        self.parametros = parametros

    def calcular(self, erro: ErroImagem, largura_quadro: int, altura_quadro: int) -> Correcao | None:
        """
        None se o erro esta dentro da zona morta (placa centralizada).
        Senao, a correcao proporcional de cada eixo, saturada em passo_maximo_graus.
        Um eixo dentro da zona morta recebe 0 (corrige so o que precisa).
        """
        p = self.parametros
        if not fora_da_zona_morta(erro, largura_quadro, altura_quadro, p.zona_morta):
            return None

        # Eixo ja centralizado nao se move: evita "tremer" um eixo por causa do outro.
        erro_efetivo = ErroImagem(
            x=erro.x if abs(erro.x) > p.zona_morta * largura_quadro else 0.0,
            y=erro.y if abs(erro.y) > p.zona_morta * altura_quadro else 0.0,
        )
        bruta = pixels_para_graus(erro_efetivo, p.graus_por_pixel_base, p.graus_por_pixel_topo)
        return Correcao(
            delta_base=_saturar(p.kp * bruta.delta_base, p.passo_maximo_graus),
            delta_topo=_saturar(p.kp * bruta.delta_topo, p.passo_maximo_graus),
        )
