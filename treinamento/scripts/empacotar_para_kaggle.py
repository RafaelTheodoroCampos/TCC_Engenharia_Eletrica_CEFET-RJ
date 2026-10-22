import zipfile
from pathlib import Path

DIR_RAIZ = Path(__file__).resolve().parent.parent.parent
DIR_PROCESSADO = DIR_RAIZ / "data" / "processado"
CAMINHO_ZIP = DIR_RAIZ / "data" / "kaggle" / "placas_yolo.zip"

# So os splits completos: val_treino e uma amostra do val (nao precisa na GPU)
# e os .cache sao gerados pelo ultralytics na maquina local.
SPLITS = ("train", "val")


def empacotar_para_kaggle():
    """
    Gera data/kaggle/placas_yolo.zip com images/{train,val} e labels/{train,val}
    (RodoSol-ALPR + placas do Open Images/Roboflow, prefixo oi_) pra subir como
    Kaggle Dataset. ATENCAO: a licenca do RodoSol-ALPR proibe redistribuicao -
    o dataset no Kaggle tem que ser PRIVADO.
    """
    CAMINHO_ZIP.parent.mkdir(parents=True, exist_ok=True)

    # ZIP_STORED (sem compressao): JPG ja e comprimido, comprimir de novo
    # so gasta tempo sem reduzir o tamanho.
    with zipfile.ZipFile(CAMINHO_ZIP, "w", compression=zipfile.ZIP_STORED) as arquivo_zip:
        for split in SPLITS:
            imagens = sorted((DIR_PROCESSADO / "images" / split).glob("*.jpg"))
            sem_label = 0
            for caminho_jpg in imagens:
                caminho_label = DIR_PROCESSADO / "labels" / split / f"{caminho_jpg.stem}.txt"
                arquivo_zip.write(caminho_jpg, f"images/{split}/{caminho_jpg.name}")
                if caminho_label.exists():
                    arquivo_zip.write(caminho_label, f"labels/{split}/{caminho_label.name}")
                else:
                    sem_label += 1
            open_images = sum(1 for caminho in imagens if caminho.name.startswith("oi_"))
            print(
                f"{split}: {len(imagens)} imagens ({len(imagens) - open_images} RodoSol, "
                f"{open_images} Open Images; {sem_label} sem label)"
            )

    tamanho_mb = CAMINHO_ZIP.stat().st_size / 1024**2
    print(f"Gerado {CAMINHO_ZIP} ({tamanho_mb:.0f} MB)")


if __name__ == "__main__":
    empacotar_para_kaggle()
