import cv2


class VideoStream:

    def __init__(self, url):
        self.url = url
        self._cap = None

    def abrir(self):
        self._cap = cv2.VideoCapture(self.url)
        if not self._cap.isOpened():
            raise ConnectionError(f"nao foi possivel abrir o stream: {self.url}")

    def fechar(self):
        if self._cap is not None:
            self._cap.release()
            self._cap = None

    def frames(self):
        if self._cap is None:
            self.abrir()

        while True:
            ok, frame = self._cap.read()
            if not ok:
                continue
            yield frame

    def __enter__(self):
        self.abrir()
        return self

    def __exit__(self, *_):
        self.fechar()
