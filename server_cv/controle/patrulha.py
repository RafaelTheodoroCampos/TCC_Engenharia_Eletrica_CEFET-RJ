"""Rota de patrulha: pontos visitados em vai-e-vem, parando um tempo em cada um."""
from .parametros import ParametrosControle
from .tipos import PontoPatrulha


class RotaPatrulha:

    def __init__(self, pontos: list[PontoPatrulha]):
        """Pontos na ordem de visita. Precisa de ao menos um."""
        self.pontos = pontos

    @classmethod
    def varredura(cls, base_min: float, base_max: float, passo: float, topo: float) -> "RotaPatrulha":
        """
        Gera pontos de base_min a base_max (inclusive) a cada `passo` graus, com o topo fixo.
        Passo ~70% do campo de visao, para as imagens vizinhas se sobreporem.
        """
        raise NotImplementedError

    @classmethod
    def dos_parametros(cls, parametros: ParametrosControle) -> "RotaPatrulha":
        """Lista manual (PATRULHA_PONTOS) se houver; senao, a varredura gerada."""
        raise NotImplementedError

    def proximo(self) -> PontoPatrulha:
        """Proximo ponto em vai-e-vem: 0, 1, ..., n-1, n-2, ..., 0, 1, ... (sem repetir as pontas)."""
        raise NotImplementedError

    def ponto_mais_proximo(self, base: float) -> None:
        """
        Reposiciona a rota no ponto mais perto da base atual, para a patrulha continuar
        dali ao voltar de uma centralizacao ou do modo manual (em vez de recomecar do zero).
        """
        raise NotImplementedError
