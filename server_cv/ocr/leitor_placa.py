from abc import ABC, abstractmethod


class LeitorPlaca(ABC):

    @abstractmethod
    def ler(self, imagem_recortada) -> str | None:
        raise NotImplementedError
