"""
Contrato entre o HarpiLogix e qualquer saída para a planta (hoje OPC UA; outro protocolo
entraria como outra implementação, sem mudar o controle).

- O histórico avisa `notificar_alteracao()` depois de gravar uma placa confirmada ou uma
  validação do operador; o publicador relê as últimas placas do banco e republica.
- A saúde do sistema é consultada pelo próprio publicador a cada segundo, por uma função
  que devolve SituacaoSistema.

O publicador nunca bloqueia nem derruba quem o chama: erros ficam nele (registrados em log).
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class SituacaoSistema:
    video_ok: bool      # chegou quadro processado novo dentro do limite de idade
    automatico: bool    # modo efetivo do controle


class PublicadorLeituras(ABC):
    """Saída das placas confirmadas e da saúde do sistema para a planta."""

    @abstractmethod
    def iniciar(self) -> "PublicadorLeituras":
        """Sobe o serviço (thread própria). Devolve self, como pipeline e controle."""

    @abstractmethod
    def parar(self) -> None:
        """Encerra o serviço e libera a porta."""

    @abstractmethod
    def notificar_alteracao(self) -> None:
        """Placa nova ou validação gravada: republicar a janela. Rápido e sem exceção."""


class PublicadorNulo(PublicadorLeituras):
    """Sem integração (OPCUA_HABILITADO=false): aceita tudo e não faz nada."""

    def iniciar(self) -> "PublicadorNulo":
        return self

    def parar(self) -> None:
        pass

    def notificar_alteracao(self) -> None:
        pass
