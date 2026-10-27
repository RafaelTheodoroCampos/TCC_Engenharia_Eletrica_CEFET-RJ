"""Votacao por caractere entre varias leituras do OCR da mesma placa."""
from collections import Counter


class VotacaoPlaca:

    def __init__(self, total_leituras: int, minimo_concordancia: int):
        """Ex.: 5 leituras, minimo 3 concordando em cada posicao da placa."""
        if not 1 <= minimo_concordancia <= total_leituras:
            raise ValueError("minimo_concordancia deve estar entre 1 e total_leituras")
        self.total_leituras = total_leituras
        self.minimo_concordancia = minimo_concordancia
        self.leituras: list[str] = []

    def adicionar(self, texto: str) -> None:
        """Acrescenta uma leitura ja com formato valido (as invalidas nem entram)."""
        if not self.completa:
            self.leituras.append(texto)

    @property
    def completa(self) -> bool:
        """True quando ja ha `total_leituras` leituras."""
        return len(self.leituras) >= self.total_leituras

    def resultado(self) -> tuple[str, int] | None:
        """
        (placa, votos) se houver consenso; None se nao houver (o controle volta a
        ler ou desiste). Consenso: entre as leituras do tamanho mais comum, em CADA
        posicao o caractere mais votado tem pelo menos `minimo_concordancia` votos.
        `votos` e o menor desses placares (a posicao menos certa).

        Por caractere, e nao pela placa inteira: leituras com erros em posicoes
        diferentes (ex.: ORD3012, QRD3O12, QRD3012) ainda confirmam QRD3012.
        """
        if not self.leituras:
            return None
        tamanho = Counter(len(t) for t in self.leituras).most_common(1)[0][0]
        mesmas = [t for t in self.leituras if len(t) == tamanho]

        placa, menor_placar = [], len(mesmas)
        for posicao in range(tamanho):
            caractere, votos = Counter(t[posicao] for t in mesmas).most_common(1)[0]
            placa.append(caractere)
            menor_placar = min(menor_placar, votos)

        if menor_placar < self.minimo_concordancia:
            return None
        return "".join(placa), menor_placar

    def limpar(self) -> None:
        self.leituras.clear()
