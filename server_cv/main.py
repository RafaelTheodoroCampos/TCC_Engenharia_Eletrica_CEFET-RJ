from . import config
from .captura.video_stream import VideoStream
from .ptz.cliente_ptz import ClientePTZ


def main():
    video_stream = VideoStream(f"{config.PI_BASE_URL}/video_feed")
    cliente_ptz = ClientePTZ(config.PI_BASE_URL)

    print(f"Conectando no Pi em {config.PI_BASE_URL} ...")
    print("Status atual do PTZ:", cliente_ptz.status())

    with video_stream:
        frame = next(video_stream.frames())
        print("Frame recebido, shape:", frame.shape)


if __name__ == "__main__":
    main()
