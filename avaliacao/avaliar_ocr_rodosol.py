"""
Compara modelos de OCR nas placas de carro da divisao "testing" do RodoSol-ALPR
(nunca usada no treino do detector). Mede acerto da placa inteira e por
caractere, com e sem a correcao de formato, e o tempo por placa em CPU.

Rodar a partir da raiz do repositorio:
    server_cv\\venv\\Scripts\\python.exe -m avaliacao.avaliar_ocr_rodosol --origem <pasta do RodoSol>
"""
import argparse
import csv
import time
from dataclasses import dataclass
from pathlib import Path

import cv2

from server_cv.ocr.formato_placa import corrigir_formato
from server_cv.ocr.modelos.fast_plate_ocr_global import LeitorPlacaFastPlateOCR

DIR_RESULTADOS = Path(__file__).resolve().parent / "resultados"

MODELOS_PADRAO = (
    "cct-xs-v2-global-model",
    "cct-s-v2-global-model",
    "global-plates-mobile-vit-v2-model",
)
PASTAS_CARROS = ("cars-br", "cars-me")

# Margem em volta dos 4 cantos anotados, para o recorte parecer com a caixa
# que o detector entrega (que nao e exatamente justa na placa).
MARGEM_RECORTE = 0.05
TAMANHO_LOTE = 32
AMOSTRAS_TEMPO = 100


@dataclass
class AmostraPlaca:
    nome: str
    texto_real: str
    layout: str
    recorte: object


def _ler_anotacao(caminho_txt: Path) -> dict[str, str]:
    campos = {}
    for linha in caminho_txt.read_text(encoding="utf-8").splitlines():
        if ":" in linha:
            chave, valor = linha.split(":", 1)
            campos[chave.strip()] = valor.strip()
    return campos


def _recortar_placa(imagem, linha_corners: str):
    pontos = [tuple(map(int, par.split(","))) for par in linha_corners.split()]
    xs = [x for x, _ in pontos]
    ys = [y for _, y in pontos]
    margem_x = int((max(xs) - min(xs)) * MARGEM_RECORTE)
    margem_y = int((max(ys) - min(ys)) * MARGEM_RECORTE)
    altura, largura = imagem.shape[:2]
    x1, x2 = max(0, min(xs) - margem_x), min(largura, max(xs) + margem_x)
    y1, y2 = max(0, min(ys) - margem_y), min(altura, max(ys) + margem_y)
    # copy(): sem ela o recorte e so uma janela que mantem a imagem inteira na memoria
    # (4000 imagens de 1280x720 = ~11 GB), em vez de so os poucos KB da placa.
    return imagem[y1:y2, x1:x2].copy()


def carregar_amostras(dir_rodosol: Path, limite_por_tipo: int | None) -> list[AmostraPlaca]:
    amostras = []
    quantidade_por_pasta = dict.fromkeys(PASTAS_CARROS, 0)
    for linha in (dir_rodosol / "split.txt").read_text(encoding="utf-8").splitlines():
        caminho, divisao = linha.strip().split(";")
        caminho_jpg = dir_rodosol / caminho.removeprefix("./")
        pasta = caminho_jpg.parent.name
        if divisao != "testing" or pasta not in PASTAS_CARROS:
            continue
        # O split.txt lista todas as placas antigas antes das Mercosul: o limite
        # vale por pasta para a amostra reduzida ter os dois formatos.
        if limite_por_tipo and quantidade_por_pasta[pasta] >= limite_por_tipo:
            continue
        quantidade_por_pasta[pasta] += 1

        anotacao = _ler_anotacao(caminho_jpg.with_suffix(".txt"))
        imagem = cv2.imread(str(caminho_jpg))
        amostras.append(AmostraPlaca(
            nome=caminho_jpg.name,
            texto_real=anotacao["plate"],
            layout=anotacao["layout"],
            recorte=_recortar_placa(imagem, anotacao["corners"]),
        ))
    return amostras


def _acertos_por_caractere(lido: str, real: str) -> int:
    return sum(1 for a, b in zip(lido, real) if a == b)


def avaliar_modelo(nome_modelo: str, amostras: list[AmostraPlaca]) -> tuple[dict, list[dict]]:
    leitor = LeitorPlacaFastPlateOCR(nome_modelo)

    leituras = []
    for inicio in range(0, len(amostras), TAMANHO_LOTE):
        lote = amostras[inicio:inicio + TAMANHO_LOTE]
        leituras += leitor.ler_varias([amostra.recorte for amostra in lote])

    # Tempo medido placa a placa, como no painel (que le uma placa por quadro).
    inicio_tempo = time.perf_counter()
    for amostra in amostras[:AMOSTRAS_TEMPO]:
        leitor.ler(amostra.recorte)
    ms_por_placa = (time.perf_counter() - inicio_tempo) / min(AMOSTRAS_TEMPO, len(amostras)) * 1000

    linhas = []
    for amostra, lido in zip(amostras, leituras):
        lido = lido or ""
        corrigido = corrigir_formato(lido)
        linhas.append({
            "modelo": nome_modelo,
            "imagem": amostra.nome,
            "layout": amostra.layout,
            "real": amostra.texto_real,
            "lido": lido,
            "corrigido": corrigido,
            "acerto_lido": lido == amostra.texto_real,
            "acerto_corrigido": corrigido == amostra.texto_real,
            "caracteres_lido": _acertos_por_caractere(lido, amostra.texto_real),
            "caracteres_corrigido": _acertos_por_caractere(corrigido, amostra.texto_real),
        })

    total_caracteres = sum(len(amostra.texto_real) for amostra in amostras)
    resumo = {
        "modelo": nome_modelo,
        "placas": len(amostras),
        "placa_inteira": sum(l["acerto_lido"] for l in linhas) / len(linhas),
        "placa_inteira_corrigida": sum(l["acerto_corrigido"] for l in linhas) / len(linhas),
        "por_caractere": sum(l["caracteres_lido"] for l in linhas) / total_caracteres,
        "por_caractere_corrigido": sum(l["caracteres_corrigido"] for l in linhas) / total_caracteres,
        "ms_por_placa": ms_por_placa,
    }
    for layout in sorted({amostra.layout for amostra in amostras}):
        do_layout = [l for l in linhas if l["layout"] == layout]
        resumo[f"placa_corrigida_{layout}"] = sum(l["acerto_corrigido"] for l in do_layout) / len(do_layout)
    return resumo, linhas


def _salvar_csv(caminho: Path, linhas: list[dict]):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "w", newline="", encoding="utf-8") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=list(linhas[0]))
        escritor.writeheader()
        escritor.writerows(linhas)


def main():
    parser = argparse.ArgumentParser(description="Compara modelos de OCR no RodoSol-ALPR (testing, carros)")
    parser.add_argument("--origem", type=Path, required=True, help="Pasta raiz do RodoSol-ALPR extraido")
    parser.add_argument("--modelos", nargs="+", default=list(MODELOS_PADRAO))
    parser.add_argument(
        "--limite-por-tipo", type=int, default=None,
        help="Avaliar so N placas antigas e N Mercosul (teste rapido); sem isso, avalia as 4000",
    )
    args = parser.parse_args()

    print("Carregando e recortando as placas...")
    amostras = carregar_amostras(args.origem, args.limite_por_tipo)
    print(f"{len(amostras)} placas carregadas")

    resumos, todas_linhas = [], []
    for nome_modelo in args.modelos:
        print(f"Avaliando {nome_modelo}...")
        resumo, linhas = avaliar_modelo(nome_modelo, amostras)
        resumos.append(resumo)
        todas_linhas += linhas

    # Os CSVs contem texto das placas do RodoSol: ficam fora do git (licenca proibe redistribuir).
    _salvar_csv(DIR_RESULTADOS / "ocr_rodosol_por_placa.csv", todas_linhas)
    _salvar_csv(DIR_RESULTADOS / "ocr_rodosol_resumo.csv", resumos)

    for resumo in resumos:
        print(f"\n{resumo['modelo']} ({resumo['placas']} placas, {resumo['ms_por_placa']:.1f} ms/placa)")
        for chave, valor in resumo.items():
            if chave not in ("modelo", "placas", "ms_por_placa"):
                print(f"  {chave:<28} {valor:.1%}")


if __name__ == "__main__":
    main()
