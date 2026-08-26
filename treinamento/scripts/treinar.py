import argparse
from pathlib import Path

from ultralytics import YOLO

DIR_CONFIGS = Path(__file__).resolve().parent.parent / "configs"
DIR_MODELS = Path(__file__).resolve().parent.parent.parent / "models"


def treinar(
    modelo_base="yolo26n.pt",
    dataset_yaml=DIR_CONFIGS / "dataset.yaml",
    epocas=50,
    tamanho_imagem=640,
    batch=8,
):
    modelo = YOLO(modelo_base)
    modelo.train(
        data=str(dataset_yaml),
        epochs=epocas,
        imgsz=tamanho_imagem,
        batch=batch,
        project=str(DIR_MODELS),
        name="fine_tuning_placas",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fine-tuning do detector de placas")
    parser.add_argument("--modelo-base", default="yolo26n.pt")
    parser.add_argument("--dataset", default=str(DIR_CONFIGS / "dataset.yaml"))
    parser.add_argument("--epocas", type=int, default=50)
    parser.add_argument("--tamanho-imagem", type=int, default=640)
    parser.add_argument("--batch", type=int, default=8)
    args = parser.parse_args()

    treinar(
        modelo_base=args.modelo_base,
        dataset_yaml=args.dataset,
        epocas=args.epocas,
        tamanho_imagem=args.tamanho_imagem,
        batch=args.batch,
    )
