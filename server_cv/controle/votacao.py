"""Votacao por caractere entre varias leituras do OCR da mesma placa."""


class VotacaoPlaca:

    def __init__(self, total_leituras: int, minimo_concordancia: int):
        """Ex.: 5 leituras, minimo 3 concordando (por caractere e na placa resultante)."""
        self.total_leituras = total_leituras
        self.minimo_concordancia = minimo_concordancia
        self.leituras: list[str] = []

    def adicionar(self, texto: str) -> None:
        """Acrescenta uma leitura ja com formato valido (as invalidas nem entram)."""
        raise NotImplementedError

    @property
    def completa(self) -> bool:
        """True quando ja ha `total_leituras` leituras."""
        raise NotImplementedError

    def resultado(self) -> tuple[str, int] | None:
        """
        (placa, votos) se houver consenso: em cada posicao o caractere mais votado,
        e a placa resultante igual a pelo menos `minimo_concordancia` leituras.
        None se nao houver consenso (o controle volta a ler ou desiste).
        """
        raise NotImplementedError

    def limpar(self) -> None:
        raise NotImplementedError
