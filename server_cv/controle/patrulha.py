"""Rota de patrulha: pontos visitados em vai-e-vem, parando um tempo em cada um."""
import math

from .parametros import ParametrosControle
from .tipos import PontoPatrulha


class RotaPatrulha:

    def __init__(self, pontos: list[PontoPatrulha]):
        """Pontos na ordem de visita. Precisa de ao menos um."""
        if not pontos:
            raise ValueError("a rota de patrulha precisa de ao menos um ponto")
        self.pontos = list(pontos)
        self._indice = 0
        self._sentido = 1
        self._retomar = True   # o primeiro proximo() devolve o ponto atual, sem avancar

    @classmethod
    def varredura(cls, base_min: float, base_max: float, passo: float, topo: float) -> "RotaPatrulha":
        """
        Pontos igualmente espacados de base_min a base_max (as duas pontas incluidas),
        com espacamento de no maximo `passo` graus e o topo fixo. Passo ~70% do campo
        de visao, para as imagens vizinhas se sobreporem.
        """
        if base_max < base_min or passo <= 0:
            raise ValueError("varredura invalida: base_max < base_min ou passo <= 0")
        trechos = max(1, math.ceil((base_max - base_min) / passo)) if base_max > base_min else 0
        if trechos == 0:
            return cls([PontoPatrulha(base_min, topo)])
        espacamento = (base_max - base_min) / trechos
        return cls([PontoPatrulha(base_min + i * espacamento, topo) for i in range(trechos + 1)])

    @classmethod
    def dos_parametros(cls, parametros: ParametrosControle) -> "RotaPatrulha":
        """Lista manual (PATRULHA_PONTOS) se houver; senao, a varredura gerada."""
        if parametros.patrulha_pontos:
            return cls(list(parametros.patrulha_pontos))
        return cls.varredura(
            parametros.patrulha_base_min, parametros.patrulha_base_max,
            parametros.patrulha_passo_graus, parametros.patrulha_topo,
        )

    def proximo(self) -> PontoPatrulha:
        """Proximo ponto em vai-e-vem: 0, 1, ..., n-1, n-2, ..., 0, 1, ... (sem repetir as pontas)."""
        if self._retomar:
            self._retomar = False
            return self.pontos[self._indice]
        if len(self.pontos) > 1:
            if not 0 <= self._indice + self._sentido < len(self.pontos):
                self._sentido = -self._sentido
            self._indice += self._sentido
        return self.pontos[self._indice]

    def ponto_mais_proximo(self, base: float) -> None:
        """
        Reposiciona a rota no ponto mais perto da base atual, para a patrulha continuar
        dali ao voltar de uma centralizacao ou do modo manual (em vez de recomecar do zero).
        O proximo proximo() devolve esse ponto.
        """
        self._indice = min(range(len(self.pontos)), key=lambda i: abs(self.pontos[i].base - base))
        self._retomar = True
