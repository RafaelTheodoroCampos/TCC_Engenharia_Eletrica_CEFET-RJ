import argparse
import shutil
from pathlib import Path

from PIL import Image

DIR_DATA = Path(__file__).resolve().parent.parent.parent / "data"
DIR_BRUTOS = DIR_DATA / "brutos"
DIR_PROCESSADO = DIR_DATA / "processado"

# RodoSol-ALPR divide oficialmente em training/testing/validation (split.txt).
# So usamos training -> train e validation -> val; "testing" fica de fora do
# fine-tuning (nao ha etapa de avaliacao formal no projeto ainda, e isso
# corta o volume de trabalho pela metade, relevante pra treinar em CPU).
MAPA_DIVISAO = {"training": "train", "validation": "val"}

PASTAS_IMAGENS = ("cars-br", "cars-me")


def garantir_estrutura_pastas():
    for divisao in ("train", "val"):
        (DIR_PROCESSADO / "images" / divisao).mkdir(parents=True, exist_ok=True)
        (DIR_PROCESSADO / "labels" / divisao).mkdir(parents=True, exist_ok=True)
    DIR_BRUTOS.mkdir(parents=True, exist_ok=True)


def _ler_split_oficial(dir_dataset: Path) -> dict[str, str]:
    """Le split.txt e retorna {nome_arquivo_jpg: 'training'|'testing'|'validation'}."""
    divisao_por_imagem = {}
    with open(dir_dataset / "split.txt", encoding="utf-8") as f:
        for linha in f:
            linha = linha.strip()
            if not linha:
                continue
            caminho, divisao = linha.split(";")
            nome_arquivo = Path(caminho).name
            divisao_por_imagem[nome_arquivo] = divisao
    return divisao_por_imagem


def _corners_para_bbox_normalizado(linha_corners: str, largura: int, altura: int):
    """'x1,y1 x2,y2 x3,y3 x4,y4' -> (x_center, y_center, w, h) normalizados 0-1."""
    pontos = [tuple(map(int, par.split(","))) for par in linha_corners.split()]
    xs = [p[0] for p in pontos]
    ys = [p[1] for p in pontos]
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(ys), max(ys)

    x_center = (xmin + xmax) / 2 / largura
    y_center = (ymin + ymax) / 2 / altura
    largura_bbox = (xmax - xmin) / largura
    altura_bbox = (ymax - ymin) / altura
    return x_center, y_center, largura_bbox, altura_bbox


def _ler_anotacao(caminho_txt: Path) -> str:
    """Extrai a linha 'corners: ...' do arquivo de anotacao do RodoSol-ALPR."""
    with open(caminho_txt, encoding="utf-8") as f:
        for linha in f:
            if linha.startswith("corners:"):
                return linha.split(":", 1)[1].strip()
    raise ValueError(f"Anotacao sem linha 'corners:': {caminho_txt}")


def converter_rodosol_para_yolo(dir_dataset: Path):
    """
    Converte as imagens+anotacoes do RodoSol-ALPR (corners de 4 pontos) para
    o formato YOLO (bbox normalizado, classe unica license_plate), copiando
    para data/processado/{images,labels}/{train,val} conforme o split oficial.
    """
    garantir_estrutura_pastas()
    divisao_por_imagem = _ler_split_oficial(dir_dataset)

    contagem = {"train": 0, "val": 0, "ignorado": 0}

    for pasta in PASTAS_IMAGENS:
        dir_pasta = dir_dataset / "images" / pasta
        for caminho_jpg in sorted(dir_pasta.glob("*.jpg")):
            divisao_oficial = divisao_por_imagem.get(caminho_jpg.name)
            divisao = MAPA_DIVISAO.get(divisao_oficial)
            if divisao is None:
                contagem["ignorado"] += 1
                continue

            caminho_txt = caminho_jpg.with_suffix(".txt")
            linha_corners = _ler_anotacao(caminho_txt)

            with Image.open(caminho_jpg) as img:
                largura, altura = img.size

            x_center, y_center, w, h = _corners_para_bbox_normalizado(
                linha_corners, largura, altura
            )

            shutil.copy2(
                caminho_jpg, DIR_PROCESSADO / "images" / divisao / caminho_jpg.name
            )
            caminho_label = (
                DIR_PROCESSADO / "labels" / divisao / f"{caminho_jpg.stem}.txt"
            )
            caminho_label.write_text(
                f"0 {x_center:.6f} {y_center:.6f} {w:.6f} {h:.6f}\n"
            )

            contagem[divisao] += 1

    print(
        f"Convertido: {contagem['train']} treino, {contagem['val']} validacao "
        f"({contagem['ignorado']} imagens de 'testing' ignoradas)."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Converte o RodoSol-ALPR (corners) para o formato YOLO"
    )
    parser.add_argument(
        "--origem",
        type=Path,
        default=DIR_BRUTOS,
        help="Pasta raiz do RodoSol-ALPR como baixado (contem images/, split.txt)",
    )
    args = parser.parse_args()

    converter_rodosol_para_yolo(args.origem)
