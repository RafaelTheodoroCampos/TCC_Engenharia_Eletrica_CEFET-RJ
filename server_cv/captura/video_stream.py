import threading

import cv2


class VideoStream:
    """
    Le o stream MJPEG do Pi numa thread propria, sempre mantendo so o frame
    mais recente. Sem isso, um consumidor mais lento que a taxa de chegada dos
    frames (ex: rodando deteccao em CPU) acumula uma fila crescente dentro do
    cv2.VideoCapture e passa a exibir frames cada vez mais atrasados.
    """

    def __init__(self, url):
        self.url = url
        self._cap = None
        self._frame_atual = None
        self._condition = threading.Condition()
        self._rodando = False
        self._thread = None

    def abrir(self):
        self._cap = cv2.VideoCapture(self.url)
        if not self._cap.isOpened():
            raise ConnectionError(f"nao foi possivel abrir o stream: {self.url}")

        self._rodando = True
        self._thread = threading.Thread(target=self._capturar_continuamente, daemon=True)
        self._thread.start()

    def _capturar_continuamente(self):
        while self._rodando:
            ok, frame = self._cap.read()
            if not ok:
                continue
            with self._condition:
                self._frame_atual = frame
                self._condition.notify_all()

    def fechar(self):
        self._rodando = False
        if self._thread is not None:
            self._thread.join(timeout=2)
        if self._cap is not None:
            self._cap.release()
            self._cap = None

    def frames(self):
        if self._cap is None:
            self.abrir()

        while self._rodando:
            with self._condition:
                self._condition.wait()
                frame = self._frame_atual
            yield frame

    def __enter__(self):
        self.abrir()
        return self

    def __exit__(self, *_):
        self.fechar()
