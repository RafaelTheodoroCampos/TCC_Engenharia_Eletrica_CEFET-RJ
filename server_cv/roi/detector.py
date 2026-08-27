from abc import ABC, abstractmethod

from .tipos import BoundingBox


class DetectorROI(ABC):

    @abstractmethod
    def detectar(self, frame) -> list[BoundingBox]:
        raise NotImplementedError
