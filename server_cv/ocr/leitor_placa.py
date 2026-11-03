from abc import ABC, abstractmethod


class LeitorPlaca(ABC):

    @abstractmethod
    def ler(self, imagem_recortada) -> str | None:
        raise NotImplementedError

    def ler_com_confianca(self, imagem_recortada) -> tuple[str | None, tuple[float, ...] | None]:
        """Texto e a certeza do OCR em cada caractere. Leitores que não sabem a certeza devolvem None."""
        return self.ler(imagem_recortada), None
