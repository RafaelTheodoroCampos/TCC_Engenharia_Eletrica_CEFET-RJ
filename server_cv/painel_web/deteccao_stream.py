import threading
import time

import cv2

from ..visualizacao import montar_frame_apresentavel


class _SaidaAnotada:

    def __init__(self):
        self.frame_jpeg = None
        self.condition = threading.Condition()


def _loop_captura_deteccao(video_stream, detector, saida):
    fps_suavizado = None
    tempo_anterior = time.time()

    for frame in video_stream.frames():
        boxes = detector.detectar(frame)

        agora = time.time()
        fps_instantaneo = 1 / max(agora - tempo_anterior, 1e-6)
        tempo_anterior = agora
        fps_suavizado = (
            fps_instantaneo if fps_suavizado is None
            else fps_suavizado * 0.9 + fps_instantaneo * 0.1
        )

        frame_anotado = montar_frame_apresentavel(frame, boxes, fps_suavizado)
        ok, buffer = cv2.imencode(".jpg", frame_anotado)
        if not ok:
            continue

        with saida.condition:
            saida.frame_jpeg = buffer.tobytes()
            saida.condition.notify_all()


def iniciar_stream_anotado(video_stream, detector):
    saida = _SaidaAnotada()
    threading.Thread(
        target=_loop_captura_deteccao,
        args=(video_stream, detector, saida),
        daemon=True,
    ).start()
    return saida


def gerar_mjpeg(saida):
    while True:
        with saida.condition:
            saida.condition.wait()
            frame = saida.frame_jpeg

        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
        )
