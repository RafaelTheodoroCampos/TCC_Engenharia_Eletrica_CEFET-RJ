import requests

# Eixos do PTZ, com o mesmo nome das rotas do Pi (/base, /topo).
EIXOS = ("base", "topo")


class ClientePTZ:
    """Cliente HTTP da API do Raspberry Pi (raspberry_pi/app.py)."""

    def __init__(self, base_url, timeout=5):
        self.base_url = base_url
        self.timeout = timeout

    def mover(self, eixo: str, angulo: float):
        return self._post(f"/{eixo}", {"angulo": angulo})

    def mover_relativo(self, eixo: str, delta: float):
        return self._post(f"/{eixo}/relativo", {"delta": delta})

    def status(self):
        resposta = requests.get(f"{self.base_url}/status", timeout=self.timeout)
        resposta.raise_for_status()
        return resposta.json()

    def _post(self, rota, dados):
        resposta = requests.post(f"{self.base_url}{rota}", json=dados, timeout=self.timeout)
        resposta.raise_for_status()
        return resposta.json()
