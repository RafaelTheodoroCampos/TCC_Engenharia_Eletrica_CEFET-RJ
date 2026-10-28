"""
Rota de patrulha: uma grade de pontos (base x topo) percorrida em serpentina, e a ronda
faz o caminho completo de ida e depois o de volta, passando duas vezes por cada ponto.

    topo_min   P1 ──► P2 ──► P3            ida:   P1 P2 P3 P4 P5 P6 P7 P8 P9
                              │            volta: P9 P8 P7 P6 P5 P4 P3 P2 P1
               P6 ◄── P5 ◄── P4
               │
    topo_max   P7 ──► P8 ──► P9

Generica: a grade sai das faixas e dos passos configurados (passo ~70% do campo de visao
medido na calibracao), nao de um lugar especifico. A lista manual de pontos (PATRULHA_PONTOS),
quando existir, substitui a grade e tambem e feita em ida e volta.
"""
import math

from .parametros import ParametrosControle
from .tipos import PontoPatrulha


def _espacados(minimo: float, maximo: float, passo: float) -> list[float]:
    """Valores igualmente espacados de minimo a maximo (pontas incluidas), espacamento <= passo."""
    if maximo <= minimo:
        return [minimo]
    trechos = max(1, math.ceil((maximo - minimo) / passo))
    return [minimo + i * (maximo - minimo) / trechos for i in range(trechos + 1)]


class RotaPatrulha:

    def __init__(self, pontos: list[PontoPatrulha]):
        """Pontos da ida, na ordem. A volta e a mesma sequencia ao contrario."""
        if not pontos:
            raise ValueError("a rota de patrulha precisa de ao menos um ponto")
        self.pontos = list(pontos)
        self.ronda = self.pontos + self.pontos[::-1]
        self._indice = 0

    @classmethod
    def grade(cls, base_min: float, base_max: float, passo_base: float,
              topo_min: float, topo_max: float, passo_topo: float) -> "RotaPatrulha":
        """Grade em serpentina: cada linha do topo percorre a base num sentido, a seguinte no outro."""
        if passo_base <= 0 or passo_topo <= 0:
            raise ValueError("os passos da patrulha devem ser positivos")
        bases = _espacados(base_min, base_max, passo_base)
        pontos = []
        for linha, topo in enumerate(_espacados(topo_min, topo_max, passo_topo)):
            for base in (bases if linha % 2 == 0 else bases[::-1]):
                pontos.append(PontoPatrulha(base, topo))
        return cls(pontos)

    @classmethod
    def dos_parametros(cls, parametros: ParametrosControle) -> "RotaPatrulha":
        """
        Lista manual (PATRULHA_PONTOS) se houver; senao, a grade. Em ambos os casos, os pontos
        ficam dentro dos limites do PTZ (PTZ_BASE_*, PTZ_TOPO_*).
        """
        p = parametros

        def base_segura(base):
            return max(p.ptz_base_min, min(p.ptz_base_max, base))

        def topo_seguro(topo):
            return max(p.ptz_topo_min, min(p.ptz_topo_max, topo))

        if p.patrulha_pontos:
            pontos = [PontoPatrulha(base_segura(pt.base), topo_seguro(pt.topo)) for pt in p.patrulha_pontos]
            return cls(list(dict.fromkeys(pontos)))   # cortar pode gerar pontos repetidos
        return cls.grade(
            base_segura(p.patrulha_base_min), base_segura(p.patrulha_base_max), p.patrulha_passo_graus,
            topo_seguro(p.patrulha_topo_min), topo_seguro(p.patrulha_topo_max), p.patrulha_passo_topo_graus,
        )

    def proximo(self) -> PontoPatrulha:
        """Proximo ponto da ronda atual (ida e depois volta)."""
        ponto = self.ronda[self._indice]
        self._indice += 1
        return ponto

    @property
    def ronda_concluida(self) -> bool:
        return self._indice >= len(self.ronda)

    def reiniciar(self) -> None:
        """Proxima ronda comeca do primeiro ponto."""
        self._indice = 0

    def repetir_ultimo(self) -> None:
        """O ultimo ponto pedido nao foi visitado (placa no trajeto): o proximo() o devolve de novo."""
        self._indice = max(0, self._indice - 1)
