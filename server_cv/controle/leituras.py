"""Historico de placas confirmadas e a janela em que uma placa ja lida e ignorada."""
from .tipos import LeituraConfirmada


class RegistroLeituras:

    def __init__(self, tempo_ignorar_min: float, tamanho_historico: int = 100):
        self.tempo_ignorar_min = tempo_ignorar_min
        self.tamanho_historico = tamanho_historico

    def registrar(self, leitura: LeituraConfirmada) -> None:
        """Guarda no historico (os mais recentes primeiro, limitado a tamanho_historico)."""
        raise NotImplementedError

    def deve_ignorar(self, placa: str, agora: float) -> bool:
        """
        True se a placa foi confirmada ha menos de tempo_ignorar_min: evita ler para
        sempre a mesma carreta estacionada. A patrulha segue para o proximo ponto.
        """
        raise NotImplementedError

    def definir_tempo_ignorar(self, minutos: float) -> None:
        """Alterado pelo operador (painel/API). Vale para as proximas verificacoes."""
        raise NotImplementedError

    def historico(self, limite: int = 20) -> list[LeituraConfirmada]:
        raise NotImplementedError
