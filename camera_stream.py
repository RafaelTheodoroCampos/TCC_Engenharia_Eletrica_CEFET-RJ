import io
from threading import Condition

from libcamera import Transform
from picamera2 import Picamera2
from picamera2.encoders import JpegEncoder
from picamera2.outputs import FileOutput


FRAME_WIDTH = 1280
FRAME_HEIGHT = 960


class _StreamingOutput(io.BufferedIOBase):

    def __init__(self):
        self.frame = None
        self.condition = Condition()

    def write(self, buf):
        with self.condition:
            self.frame = buf
            self.condition.notify_all()


_output = _StreamingOutput()
_picam2 = None


def iniciar_camera():

    global _picam2

    _picam2 = Picamera2()

    config = _picam2.create_video_configuration(
        main={"size": (FRAME_WIDTH, FRAME_HEIGHT)},
        transform=Transform(hflip=1, vflip=1)
    )
    _picam2.configure(config)

    _picam2.start_recording(JpegEncoder(), FileOutput(_output))


def gerar_mjpeg():

    while True:
        with _output.condition:
            _output.condition.wait()
            frame = _output.frame

        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
        )
