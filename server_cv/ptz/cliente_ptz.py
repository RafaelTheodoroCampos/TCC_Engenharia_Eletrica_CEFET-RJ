import requests


class ClientePTZ:

    def __init__(self, base_url, timeout=5):
        self.base_url = base_url
        self.timeout = timeout

    def mover_base(self, angulo):
        return self._post("/base", {"angulo": angulo})

    def mover_base_relativo(self, delta):
        return self._post("/base/relativo", {"delta": delta})

    def mover_topo(self, angulo):
        return self._post("/topo", {"angulo": angulo})

    def mover_topo_relativo(self, delta):
        return self._post("/topo/relativo", {"delta": delta})

    def status(self):
        resposta = requests.get(f"{self.base_url}/status", timeout=self.timeout)
        resposta.raise_for_status()
        return resposta.json()

    def _post(self, rota, dados):
        resposta = requests.post(f"{self.base_url}{rota}", json=dados, timeout=self.timeout)
        resposta.raise_for_status()
        return resposta.json()
