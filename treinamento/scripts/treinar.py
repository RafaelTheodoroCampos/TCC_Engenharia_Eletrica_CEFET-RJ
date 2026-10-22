import argparse
import contextlib
import ctypes
import sys
from pathlib import Path

from ultralytics import YOLO

DIR_CONFIGS = Path(__file__).resolve().parent.parent / "configs"
DIR_MODELS = Path(__file__).resolve().parent.parent.parent / "models"


CAMINHO_ULTIMO_CHECKPOINT = DIR_MODELS / "fine_tuning_placas" / "weights" / "last.pt"

# Windows suspende por inatividade de mouse/teclado mesmo com a CPU a 100% -
# o treino roda por dezenas de minutos sem input nenhum e o processo morre no
# meio. SetThreadExecutionState pede ao Windows pra nao suspender enquanto o
# processo estiver rodando (mesma API que players de video usam); so vale
# durante a execucao, nao muda nenhuma configuracao permanente do sistema.
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


@contextlib.contextmanager
def impedir_suspensao_do_windows():
    if sys.platform != "win32":
        yield
        return
    ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    try:
        yield
    finally:
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)


def treinar(
    modelo_base="yolo26n.pt",
    dataset_yaml=DIR_CONFIGS / "dataset_treino.yaml",
    epocas=15,
    tamanho_imagem=640,
    batch=8,
    workers=4,
    paciencia=5,
):
    modelo = YOLO(modelo_base)
    with impedir_suspensao_do_windows():
        modelo.train(
            data=str(dataset_yaml),
            epochs=epocas,
            imgsz=tamanho_imagem,
            batch=batch,
            workers=workers,
            patience=paciencia,
            project=str(DIR_MODELS),
            name="fine_tuning_placas",
        )


def retomar_treino():
    """Retoma um treino interrompido a partir do ultimo checkpoint salvo."""
    if not CAMINHO_ULTIMO_CHECKPOINT.exists():
        raise FileNotFoundError(
            f"Nenhum checkpoint encontrado em {CAMINHO_ULTIMO_CHECKPOINT}"
        )
    modelo = YOLO(str(CAMINHO_ULTIMO_CHECKPOINT))
    with impedir_suspensao_do_windows():
        modelo.train(resume=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fine-tuning do detector de placas")
    parser.add_argument("--modelo-base", default="yolo26n.pt")
    parser.add_argument("--dataset", default=str(DIR_CONFIGS / "dataset_treino.yaml"))
    parser.add_argument("--epocas", type=int, default=15)
    parser.add_argument("--tamanho-imagem", type=int, default=640)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument(
        "--paciencia",
        type=int,
        default=5,
        help="Epocas sem melhora antes de parar cedo (early stopping)",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Retoma o ultimo treino interrompido a partir do checkpoint salvo",
    )
    args = parser.parse_args()

    if args.resume:
        retomar_treino()
    else:
        treinar(
            modelo_base=args.modelo_base,
            dataset_yaml=args.dataset,
            epocas=args.epocas,
            tamanho_imagem=args.tamanho_imagem,
            batch=args.batch,
            workers=args.workers,
            paciencia=args.paciencia,
        )
