"""
Quem manda nos servos: o operador (MANUAL) ou o controle (AUTOMATICO).

Regras (decididas em 27/10/2026):
- O botao do painel escolhe o modo desejado (manual ou automatico).
- Com o automatico ligado, qualquer comando do D-pad pausa o automatico (modo efetivo
  MANUAL). Ele volta sozinho depois de `tempo_retorno_s` sem comandos manuais, ou
  quando o operador aperta o botao de novo.
- Se o operador escolheu MANUAL pelo botao, fica manual: o retorno por tempo so vale
  para uma pausa causada pelo D-pad com o automatico ligado.
- O sistema inicia em MANUAL.
"""
import threading

from .tipos import Modo


class ArbitroModo:
    """Chamado pela API (botao, D-pad) e consultado pela thread do controle: thread-safe."""

    def __init__(self, tempo_retorno_s: float):
        self.tempo_retorno_s = tempo_retorno_s
        self._escolhido = Modo.MANUAL
        self._ultimo_comando_manual: float | None = None
        self._lock = threading.Lock()

    @property
    def escolhido(self) -> Modo:
        with self._lock:
            return self._escolhido

    def escolher(self, modo: Modo) -> None:
        """Botao do painel / POST /controle/modo. Escolher AUTOMATICO desfaz uma pausa do D-pad."""
        with self._lock:
            self._escolhido = modo
            self._ultimo_comando_manual = None

    def comando_manual(self, agora: float) -> None:
        """Chamado a cada comando do D-pad (rotas /<eixo> e /<eixo>/relativo)."""
        with self._lock:
            if self._escolhido is Modo.AUTOMATICO:
                self._ultimo_comando_manual = agora

    def modo_efetivo(self, agora: float) -> Modo:
        """O que vale agora, ja considerando a pausa do D-pad e o retorno por tempo."""
        return Modo.MANUAL if self._em_pausa_ou_manual(agora) else Modo.AUTOMATICO

    def segundos_para_retorno(self, agora: float) -> float | None:
        """Quanto falta para o automatico voltar sozinho (None se nao houver pausa). Para o painel."""
        with self._lock:
            if self._escolhido is not Modo.AUTOMATICO or self._ultimo_comando_manual is None:
                return None
            restante = self.tempo_retorno_s - (agora - self._ultimo_comando_manual)
            return restante if restante > 0 else None

    def _em_pausa_ou_manual(self, agora: float) -> bool:
        with self._lock:
            if self._escolhido is Modo.MANUAL:
                return True
            return (self._ultimo_comando_manual is not None
                    and agora - self._ultimo_comando_manual < self.tempo_retorno_s)
