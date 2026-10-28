import requests

# Eixos do PTZ, com o mesmo nome das rotas do Pi (/base, /topo).
EIXOS = ("base", "topo")
LIMITES_DO_SERVO = (0.0, 180.0)   # o que o Pi aceita; os limites da montagem ficam dentro disso


class ForaDoLimite(ValueError):
    """Comando recusado: o alvo passaria do limite do eixo. A camera nao se move."""

    def __init__(self, eixo: str, angulo: float, minimo: float, maximo: float):
        super().__init__(f"{eixo}: {angulo:g}° fora do limite ({minimo:g}° a {maximo:g}°)")


class ClientePTZ:
    """
    Cliente HTTP da API do Raspberry Pi (raspberry_pi/app.py).

    Regra geral de seguranca: TODO movimento do servidor (patrulha, centralizacao e D-pad)
    passa por aqui. Um comando cujo alvo final passaria do limite do eixo e RECUSADO
    inteiro (ForaDoLimite) e nada e enviado ao Pi. Movimento relativo e convertido em
    absoluto (alvo atual + delta) para essa verificacao valer tambem para ele.
    """

    def __init__(self, base_url, timeout=5, limites: dict[str, tuple[float, float]] | None = None):
        self.base_url = base_url
        self.timeout = timeout
        self.limites = limites or {eixo: LIMITES_DO_SERVO for eixo in EIXOS}

    def dentro_do_limite(self, eixo: str, angulo: float) -> bool:
        minimo, maximo = self.limites[eixo]
        return minimo <= angulo <= maximo

    def limitar(self, eixo: str, angulo: float) -> float:
        """Para quem PLANEJA movimentos (o controle automatico): o alvo mais proximo dentro do limite."""
        minimo, maximo = self.limites[eixo]
        return max(minimo, min(maximo, float(angulo)))

    def mover(self, eixo: str, angulo: float):
        if not self.dentro_do_limite(eixo, angulo):
            raise ForaDoLimite(eixo, angulo, *self.limites[eixo])
        return self._post(f"/{eixo}", {"angulo": angulo})

    def mover_relativo(self, eixo: str, delta: float):
        return self.mover(eixo, self.status()[eixo]["alvo"] + delta)

    def status(self):
        """Posicao de cada eixo (Pi) acrescida dos limites (min, max) do servidor."""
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
