"""Votação por caractere entre várias leituras do OCR da mesma placa."""
from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class ResultadoVotacao:
    placa: str
    votos: int                                    # o menor placar entre as posições (a posição menos certa)
    placar: tuple[int, ...]                       # votos do caractere vencedor em cada posição
    confiancas: tuple[float, ...] | None = None   # certeza média do OCR no caractere vencedor de cada posição


class VotacaoPlaca:

    def __init__(self, total_leituras: int, minimo_concordancia: int):
        """Ex.: 5 leituras, mínimo 3 concordando em cada posição da placa."""
        if not 1 <= minimo_concordancia <= total_leituras:
            raise ValueError("minimo_concordancia deve estar entre 1 e total_leituras")
        self.total_leituras = total_leituras
        self.minimo_concordancia = minimo_concordancia
        self.leituras: list[str] = []
        self._confiancas: list[tuple[float, ...] | None] = []

    def adicionar(self, texto: str, confiancas: tuple[float, ...] | None = None) -> None:
        """Acrescenta uma leitura já com formato válido (as inválidas nem entram)."""
        if not self.completa:
            self.leituras.append(texto)
            self._confiancas.append(confiancas)

    @property
    def completa(self) -> bool:
        """True quando já há `total_leituras` leituras."""
        return len(self.leituras) >= self.total_leituras

    def resultado(self) -> tuple[str, int] | None:
        """(placa, votos) se houver consenso; None se não houver. Ver detalhes()."""
        detalhes = self.detalhes()
        return (detalhes.placa, detalhes.votos) if detalhes else None

    def detalhes(self) -> ResultadoVotacao | None:
        """
        Consenso: entre as leituras do tamanho mais comum, em CADA posição o caractere mais
        votado tem pelo menos `minimo_concordancia` votos. `votos` é o menor desses placares.

        Por caractere, e não pela placa inteira: leituras com erros em posições diferentes
        (ex.: ORD3012, QRD3O12, QRD3012) ainda confirmam QRD3012.

        A certeza de cada posição é a média da certeza do OCR nas leituras que votaram no
        caractere vencedor: é ela que diz se um caractere foi lido com dúvida (resolução pela frota).
        """
        if not self.leituras:
            return None
        tamanho = Counter(len(t) for t in self.leituras).most_common(1)[0][0]
        mesmas = [(t, c) for t, c in zip(self.leituras, self._confiancas) if len(t) == tamanho]

        placa, placar, confiancas = [], [], []
        for posicao in range(tamanho):
            caractere, votos = Counter(t[posicao] for t, _ in mesmas).most_common(1)[0]
            placa.append(caractere)
            placar.append(votos)
            certezas = [c[posicao] for t, c in mesmas if t[posicao] == caractere and c]
            confiancas.append(sum(certezas) / len(certezas) if certezas else None)

        if min(placar) < self.minimo_concordancia:
            return None
        return ResultadoVotacao(
            "".join(placa), min(placar), tuple(placar),
            tuple(confiancas) if all(c is not None for c in confiancas) else None,
        )

    def limpar(self) -> None:
        self.leituras.clear()
        self._confiancas.clear()
