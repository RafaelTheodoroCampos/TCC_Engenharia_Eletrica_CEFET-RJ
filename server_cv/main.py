from . import config
from .captura.video_stream import VideoStream
from .descoberta_pi import resolver_host_do_pi
from .ptz.cliente_ptz import ClientePTZ


def main():
    host_pi = resolver_host_do_pi(config.PI_HOST, config.PI_PORT)
    base_url = f"http://{host_pi}:{config.PI_PORT}"

    video_stream = VideoStream(f"{base_url}/video_feed")
    cliente_ptz = ClientePTZ(base_url)

    print(f"Conectando no Pi em {base_url} ...")
    print("Status atual do PTZ:", cliente_ptz.status())

    with video_stream:
        frame = next(video_stream.frames())
        print("Frame recebido, shape:", frame.shape)


if __name__ == "__main__":
    main()
