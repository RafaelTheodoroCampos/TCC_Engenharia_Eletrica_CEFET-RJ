import requests

# Eixos do PTZ, com o mesmo nome das rotas do Pi (/base, /topo).
EIXOS = ("base", "topo")
LIMITES_DO_SERVO = (0.0, 180.0)   # o que o Pi aceita; os limites seguros ficam dentro disso


class ClientePTZ:
    """
    Cliente HTTP da API do Raspberry Pi (raspberry_pi/app.py).

    Regra geral de seguranca: TODO movimento do servidor (patrulha, centralizacao e D-pad)
    passa por aqui, e o alvo final e sempre cortado para os limites seguros de cada eixo.
    Movimento relativo vira absoluto (alvo atual + delta, cortado): nunca um delta "cego",
    que poderia levar o eixo alem do limite mecanico.
    """

    def __init__(self, base_url, timeout=5, limites: dict[str, tuple[float, float]] | None = None):
        self.base_url = base_url
        self.timeout = timeout
        self.limites = limites or {eixo: LIMITES_DO_SERVO for eixo in EIXOS}

    def limitar(self, eixo: str, angulo: float) -> float:
        minimo, maximo = self.limites[eixo]
        return max(minimo, min(maximo, float(angulo)))

    def mover(self, eixo: str, angulo: float):
        return self._post(f"/{eixo}", {"angulo": self.limitar(eixo, angulo)})

    def mover_relativo(self, eixo: str, delta: float):
        alvo_atual = self.status()[eixo]["alvo"]
        return self.mover(eixo, alvo_atual + delta)

    def status(self):
        """Posicao de cada eixo (Pi) acrescida dos limites seguros (min, max) do servidor."""
        resposta = requests.get(f"{self.base_url}/status", timeout=self.timeout)
        resposta.raise_for_status()
        dados = resposta.json()
        for eixo, (minimo, maximo) in self.limites.items():
            dados[eixo].update({"min": minimo, "max": maximo})
        return dados

    def _post(self, rota, dados):
        resposta = requests.post(f"{self.base_url}{rota}", json=dados, timeout=self.timeout)
        resposta.raise_for_status()
        return resposta.json()
