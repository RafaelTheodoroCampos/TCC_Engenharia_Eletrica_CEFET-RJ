import cv2

from . import config
from .captura.video_stream import VideoStream
from .descoberta_pi import resolver_host_do_pi
from .roi.modelos.yolov5_placas_terceiros import DetectorYoloV5PlacasTerceiros


def main():
    print("Carregando modelo de deteccao de placas...")
    detector = DetectorYoloV5PlacasTerceiros()

    host_pi = resolver_host_do_pi(config.PI_HOST, config.PI_PORT)
    base_url = f"http://{host_pi}:{config.PI_PORT}"

    video_stream = VideoStream(f"{base_url}/video_feed")
    print(f"Conectando no stream do Pi em {base_url} ...")

    with video_stream:
        for frame in video_stream.frames():
            for box in detector.detectar(frame):
                cv2.rectangle(frame, (box.x1, box.y1), (box.x2, box.y2), (0, 255, 0), 2)
                rotulo = f"{box.classe} {box.score:.2f}"
                cv2.putText(
                    frame, rotulo, (box.x1, max(0, box.y1 - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2,
                )

            cv2.imshow("Deteccao de placa - ao vivo (pressione 'q' para sair)", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
