"""Historico de placas confirmadas e a janela em que uma placa ja lida e ignorada."""
import threading
from collections import deque

from .tipos import LeituraConfirmada


class RegistroLeituras:
    """Usado pela thread do controle (registra) e pela API (consulta, altera o tempo): thread-safe."""

    def __init__(self, tempo_ignorar_min: float, tamanho_historico: int = 100):
        self.tempo_ignorar_min = tempo_ignorar_min
        self.tamanho_historico = tamanho_historico
        self._historico: deque[LeituraConfirmada] = deque(maxlen=tamanho_historico)
        self._ultima_confirmacao: dict[str, float] = {}
        self._lock = threading.Lock()

    def registrar(self, leitura: LeituraConfirmada) -> None:
        """Guarda no historico (os mais recentes primeiro, limitado a tamanho_historico)."""
        with self._lock:
            self._historico.appendleft(leitura)
            self._ultima_confirmacao[leitura.placa] = leitura.horario

    def deve_ignorar(self, placa: str, agora: float) -> bool:
        """
        True se a placa foi confirmada ha menos de tempo_ignorar_min: evita ler para
        sempre a mesma carreta estacionada. A patrulha segue para o proximo ponto.
        """
        with self._lock:
            ultima = self._ultima_confirmacao.get(placa)
            return ultima is not None and agora - ultima < self.tempo_ignorar_min * 60

    def definir_tempo_ignorar(self, minutos: float) -> None:
        """Alterado pelo operador (painel/API). Vale para as proximas verificacoes."""
        if minutos < 0:
            raise ValueError("o tempo para ignorar uma placa nao pode ser negativo")
        with self._lock:
            self.tempo_ignorar_min = minutos

    def historico(self, limite: int = 20) -> list[LeituraConfirmada]:
        with self._lock:
            return list(self._historico)[:limite]
