import json
import shutil
import statistics
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path

DIR_DATA = Path(__file__).resolve().parent.parent.parent / "data"
DIR_BRUTOS = DIR_DATA / "brutos" / "open_images_placas"
DIR_PROCESSADO = DIR_DATA / "processado"

# Mesmo dataset usado no modelo de terceiros (keremberke/yolov5n-license-plate):
# subconjunto do Open Images exportado pelo Roboflow, licenca CC BY 4.0.
# Fotos variadas (placas de varios paises, tamanhos e angulos) - complementa o
# RodoSol-ALPR, que so tem placa pequena vista de camera fixa de pedagio.
URL_BASE = "https://huggingface.co/datasets/keremberke/license-plate-object-detection/resolve/main/data"

# "test" fica de fora, como o "testing" do RodoSol em preparar_dataset.py.
MAPA_DIVISAO = {"train": "train", "valid": "val"}

NOME_ANOTACOES = "_annotations.coco.json"

# Prefixo nos nomes de arquivo: evita colisao com as imagens do RodoSol
# (img_000003.jpg...) e permite separar as metricas por origem depois.
PREFIXO = "oi_"


def baixar_zips():
    DIR_BRUTOS.mkdir(parents=True, exist_ok=True)
    for divisao_origem in MAPA_DIVISAO:
        destino = DIR_BRUTOS / f"{divisao_origem}.zip"
        if destino.exists():
            print(f"{destino.name} ja baixado")
            continue
        print(f"Baixando {divisao_origem}.zip...")
        temporario = destino.with_suffix(".zip.part")
        urllib.request.urlretrieve(f"{URL_BASE}/{divisao_origem}.zip", temporario)
        temporario.rename(destino)


def _coco_para_bbox_normalizado(bbox, largura: int, altura: int):
    """COCO [x_min, y_min, w, h] em pixels -> (x_center, y_center, w, h) normalizados 0-1."""
    x_min, y_min, w, h = bbox
    return (
        (x_min + w / 2) / largura,
        (y_min + h / 2) / altura,
        w / largura,
        h / altura,
    )


def converter_open_images_para_yolo():
    """
    Converte os zips COCO do Roboflow para o formato YOLO (classe unica
    license_plate) em data/processado/{images,labels}/{train,val}, ao lado
    das imagens do RodoSol-ALPR.
    """
    for divisao_origem, divisao in MAPA_DIVISAO.items():
        dir_imagens = DIR_PROCESSADO / "images" / divisao
        dir_labels = DIR_PROCESSADO / "labels" / divisao
        dir_imagens.mkdir(parents=True, exist_ok=True)
        dir_labels.mkdir(parents=True, exist_ok=True)

        with zipfile.ZipFile(DIR_BRUTOS / f"{divisao_origem}.zip") as arquivo_zip:
            nome_json = next(n for n in arquivo_zip.namelist() if n.endswith(NOME_ANOTACOES))
            pasta_no_zip = nome_json[: -len(NOME_ANOTACOES)]
            coco = json.loads(arquivo_zip.read(nome_json))

            anotacoes_por_imagem = defaultdict(list)
            for anotacao in coco["annotations"]:
                anotacoes_por_imagem[anotacao["image_id"]].append(anotacao)

            larguras_relativas = []
            sem_placa = 0
            for imagem in coco["images"]:
                nome_destino = PREFIXO + Path(imagem["file_name"]).name
                with arquivo_zip.open(pasta_no_zip + imagem["file_name"]) as origem, open(
                    dir_imagens / nome_destino, "wb"
                ) as destino:
                    shutil.copyfileobj(origem, destino)

                # Imagem sem placa vira label vazio: o YOLO usa como exemplo negativo.
                linhas = []
                for anotacao in anotacoes_por_imagem[imagem["id"]]:
                    x_center, y_center, w, h = _coco_para_bbox_normalizado(
                        anotacao["bbox"], imagem["width"], imagem["height"]
                    )
                    linhas.append(f"0 {x_center:.6f} {y_center:.6f} {w:.6f} {h:.6f}\n")
                    larguras_relativas.append(w)
                if not linhas:
                    sem_placa += 1
                (dir_labels / f"{Path(nome_destino).stem}.txt").write_text("".join(linhas))

        print(
            f"{divisao}: {len(coco['images'])} imagens, {len(larguras_relativas)} placas "
            f"({sem_placa} imagens sem placa); largura da placa em fracao da imagem: "
            f"mediana {statistics.median(larguras_relativas):.3f}, "
            f"max {max(larguras_relativas):.3f}"
        )


if __name__ == "__main__":
    baixar_zips()
    converter_open_images_para_yolo()
