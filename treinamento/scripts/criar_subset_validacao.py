import os
import random
import shutil
from pathlib import Path

DIR_PROCESSADO = Path(__file__).resolve().parent.parent.parent / "data" / "processado"

TAMANHO_SUBSET = 500
SEMENTE_ALEATORIA = 42


def _linkar_ou_copiar(origem: Path, destino: Path):
    if destino.exists():
        return
    try:
        os.link(origem, destino)
    except OSError:
        shutil.copy2(origem, destino)


def criar_subset_validacao(tamanho=TAMANHO_SUBSET):
    """
    Cria data/processado/{images,labels}/val_treino com uma amostra aleatoria
    do val completo (2000 imgs) - usado durante o treino pra dar feedback
    rapido a cada epoca, sem pagar o custo de validar nas 2000 toda vez.
    A validacao completa (val/) fica intacta pra avaliacao final do modelo.
    """
    dir_imagens_val = DIR_PROCESSADO / "images" / "val"
    imagens = sorted(dir_imagens_val.glob("*.jpg"))

    random.Random(SEMENTE_ALEATORIA).shuffle(imagens)
    amostra = imagens[:tamanho]

    dir_imagens_destino = DIR_PROCESSADO / "images" / "val_treino"
    dir_labels_destino = DIR_PROCESSADO / "labels" / "val_treino"
    dir_imagens_destino.mkdir(parents=True, exist_ok=True)
    dir_labels_destino.mkdir(parents=True, exist_ok=True)

    for caminho_jpg in amostra:
        caminho_label = DIR_PROCESSADO / "labels" / "val" / f"{caminho_jpg.stem}.txt"
        _linkar_ou_copiar(caminho_jpg, dir_imagens_destino / caminho_jpg.name)
        _linkar_ou_copiar(caminho_label, dir_labels_destino / caminho_label.name)

    print(f"Subconjunto de validacao criado: {len(amostra)} imagens em val_treino/")


if __name__ == "__main__":
    criar_subset_validacao()
