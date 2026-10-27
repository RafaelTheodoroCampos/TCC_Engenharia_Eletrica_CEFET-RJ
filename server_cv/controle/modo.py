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
from .tipos import Modo


class ArbitroModo:

    def __init__(self, tempo_retorno_s: float):
        self.tempo_retorno_s = tempo_retorno_s

    def escolher(self, modo: Modo) -> None:
        """Botao do painel / POST /controle/modo. Escolher AUTOMATICO desfaz uma pausa do D-pad."""
        raise NotImplementedError

    def comando_manual(self, agora: float) -> None:
        """Chamado a cada comando do D-pad (rotas /<eixo> e /<eixo>/relativo)."""
        raise NotImplementedError

    def modo_efetivo(self, agora: float) -> Modo:
        """O que vale agora, ja considerando a pausa do D-pad e o retorno por tempo."""
        raise NotImplementedError

    def segundos_para_retorno(self, agora: float) -> float | None:
        """Quanto falta para o automatico voltar sozinho (None se nao houver pausa). Para o painel."""
        raise NotImplementedError
