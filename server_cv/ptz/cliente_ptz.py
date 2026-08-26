import requests


class ClientePTZ:

    def __init__(self, base_url, timeout=5):
        self.base_url = base_url
        self.timeout = timeout

    def mover_base(self, angulo):
        resposta = requests.post(
            f"{self.base_url}/base",
            json={"angulo": angulo},
            timeout=self.timeout,
        )
        resposta.raise_for_status()
        return resposta.json()

    def mover_base_relativo(self, delta):
        resposta = requests.post(
            f"{self.base_url}/base/relativo",
            json={"delta": delta},
            timeout=self.timeout,
        )
        resposta.raise_for_status()
        return resposta.json()

    def mover_topo(self, angulo):
        resposta = requests.post(
            f"{self.base_url}/topo",
            json={"angulo": angulo},
            timeout=self.timeout,
        )
        resposta.raise_for_status()
        return resposta.json()

    def mover_topo_relativo(self, delta):
        resposta = requests.post(
            f"{self.base_url}/topo/relativo",
            json={"delta": delta},
            timeout=self.timeout,
        )
        resposta.raise_for_status()
        return resposta.json()

    def status(self):
        resposta = requests.get(f"{self.base_url}/status", timeout=self.timeout)
        resposta.raise_for_status()
        return resposta.json()
