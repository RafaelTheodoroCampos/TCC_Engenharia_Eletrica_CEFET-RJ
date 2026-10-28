"""Historico de placas confirmadas, validacao do operador e a janela em que uma placa ja lida e ignorada."""
import threading
from collections import deque
from dataclasses import dataclass

from .tipos import LeituraConfirmada


@dataclass
class RegistroPlaca:
    """Uma placa confirmada no historico, com a avaliacao do operador."""

    id: int
    leitura: LeituraConfirmada
    validacao: bool | None = None   # operador: True = o modelo acertou, False = errou, None = nao avaliou


class RegistroLeituras:
    """Usado pela thread do controle (registra) e pela API (consulta, valida, altera o tempo): thread-safe."""

    def __init__(self, tempo_ignorar_min: float, tamanho_historico: int = 100):
        self.tempo_ignorar_min = tempo_ignorar_min
        self.tamanho_historico = tamanho_historico
        self._historico: deque[RegistroPlaca] = deque(maxlen=tamanho_historico)
        self._ultima_confirmacao: dict[str, float] = {}
        self._proximo_id = 1
        self._lock = threading.Lock()

    def registrar(self, leitura: LeituraConfirmada) -> RegistroPlaca:
        """Guarda no historico (os mais recentes primeiro, limitado a tamanho_historico)."""
        with self._lock:
            registro = RegistroPlaca(self._proximo_id, leitura)
            self._proximo_id += 1
            self._historico.appendleft(registro)
            self._ultima_confirmacao[leitura.placa] = leitura.horario
            return registro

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

    def historico(self, limite: int = 20) -> list[RegistroPlaca]:
        with self._lock:
            return list(self._historico)[:limite]

    def obter(self, id_registro: int) -> RegistroPlaca | None:
        with self._lock:
            return next((r for r in self._historico if r.id == id_registro), None)

    def validar(self, id_registro: int, correta: bool | None) -> RegistroPlaca | None:
        """Avaliacao do operador (None desfaz). Devolve None se o registro nao existe (ou saiu do historico)."""
        with self._lock:
            registro = next((r for r in self._historico if r.id == id_registro), None)
            if registro is not None:
                registro.validacao = correta
            return registro

    def resumo_validacao(self) -> tuple[int, int]:
        """(validadas, acertos) em todo o historico: a taxa de acerto observada pelo operador."""
        with self._lock:
            avaliadas = [r.validacao for r in self._historico if r.validacao is not None]
            return len(avaliadas), sum(avaliadas)
