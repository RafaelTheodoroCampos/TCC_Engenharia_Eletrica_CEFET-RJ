"""
Compara os detectores de placa (terceiros, proprio v1 e proprio v2) num dataset
no formato YOLO que nenhum deles viu no treino. Gera tabelas LaTeX e figuras
para o texto do TCC em avaliacao/resultados/deteccao/.

Rodar a partir da raiz do repositorio:
    server_cv\\venv\\Scripts\\python.exe -m avaliacao.avaliar_detectores --dataset <pasta> --limite 300
"""
import argparse
import csv
import random
import time
import warnings
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from ultralytics.utils.metrics import ap_per_class

from server_cv import config
from server_cv.roi.modelos.yolo26n_placas_proprio import DetectorYolo26nPlacasProprio
from server_cv.roi.modelos.yolov5_placas_terceiros import DetectorYoloV5PlacasTerceiros

# O pacote yolov5 (detector de terceiros) emite um FutureWarning do torch a cada imagem.
warnings.filterwarnings("ignore", category=FutureWarning)

DIR_RAIZ = Path(__file__).resolve().parent.parent
DIR_SAIDA_PADRAO = Path(__file__).resolve().parent / "resultados" / "deteccao"

# Confianca minima baixa para levantar a curva precisao x recall inteira.
CONFIANCA_CURVA = 0.001
LIMIARES_IOU = np.linspace(0.5, 0.95, 10)
EXTENSOES_IMAGEM = (".jpg", ".jpeg", ".png", ".bmp")

# Faixas de largura da placa em relacao a largura da imagem.
FAIXAS_TAMANHO = (("< 5%", 0.0, 0.05), ("5 a 15%", 0.05, 0.15), ("15 a 30%", 0.15, 0.30), ("> 30%", 0.30, 1.01))

DETECTORES = {
    "Terceiros (YOLOv5n)": lambda: DetectorYoloV5PlacasTerceiros(confianca_minima=CONFIANCA_CURVA),
    "Próprio v1 (só RodoSol)": lambda: DetectorYolo26nPlacasProprio(
        DIR_RAIZ / "models" / "yolo26n_placas_kaggle" / "weights" / "best.pt", confianca_minima=CONFIANCA_CURVA),
    "Próprio v2 (RodoSol + Open Images)": lambda: DetectorYolo26nPlacasProprio(
        DIR_RAIZ / "models" / "yolo26n_placas_v2" / "weights" / "best.pt", confianca_minima=CONFIANCA_CURVA),
}
CORES = {"Terceiros (YOLOv5n)": "#7f7f7f", "Próprio v1 (só RodoSol)": "#e08a2c", "Próprio v2 (RodoSol + Open Images)": "#1f6fb4"}


@dataclass
class ResultadoImagem:
    caminho: Path
    largura: int
    reais: np.ndarray                  # (n, 4) xyxy em pixels
    previstas: np.ndarray = None       # (m, 4) xyxy em pixels
    confiancas: np.ndarray = None      # (m,)
    acertos: np.ndarray = None         # (m, 10) previsao casou com uma placa real em cada IoU
    real_encontrada: np.ndarray = None  # (n,) maior confianca entre previsoes que casaram a 0,5


@dataclass
class ResultadoModelo:
    nome: str
    imagens: list = field(default_factory=list)
    ms_por_imagem: float = 0.0


def carregar_dataset(dirs_dataset: list[Path], limite: int | None, semente: int) -> list[tuple[Path, Path]]:
    imagens = sorted(p for d in dirs_dataset for p in d.rglob("*") if p.suffix.lower() in EXTENSOES_IMAGEM and "images" in p.parts)
    pares = [(img, Path(*[("labels" if parte == "images" else parte) for parte in img.parts]).with_suffix(".txt"))
             for img in imagens]
    pares = [(img, rotulo) for img, rotulo in pares if rotulo.exists()]
    random.Random(semente).shuffle(pares)
    return pares[:limite] if limite else pares


def _ler_rotulos_yolo(caminho: Path, largura: int, altura: int) -> np.ndarray:
    # Todas as classes do dataset contam como placa (alguns separam carro/moto).
    caixas = []
    for linha in caminho.read_text().splitlines():
        valores = linha.split()
        if len(valores) < 5:
            continue
        cx, cy, w, h = map(float, valores[1:5])
        caixas.append([(cx - w / 2) * largura, (cy - h / 2) * altura, (cx + w / 2) * largura, (cy + h / 2) * altura])
    return np.array(caixas, dtype=float).reshape(-1, 4)


def _iou(caixas_a: np.ndarray, caixas_b: np.ndarray) -> np.ndarray:
    x1 = np.maximum(caixas_a[:, None, 0], caixas_b[None, :, 0])
    y1 = np.maximum(caixas_a[:, None, 1], caixas_b[None, :, 1])
    x2 = np.minimum(caixas_a[:, None, 2], caixas_b[None, :, 2])
    y2 = np.minimum(caixas_a[:, None, 3], caixas_b[None, :, 3])
    intersecao = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area_a = (caixas_a[:, 2] - caixas_a[:, 0]) * (caixas_a[:, 3] - caixas_a[:, 1])
    area_b = (caixas_b[:, 2] - caixas_b[:, 0]) * (caixas_b[:, 3] - caixas_b[:, 1])
    return intersecao / (area_a[:, None] + area_b[None, :] - intersecao + 1e-9)


def _casar(previstas, confiancas, reais):
    """Casamento guloso por IoU (mesmo criterio da ultralytics), em cada limiar de IoU."""
    acertos = np.zeros((len(previstas), len(LIMIARES_IOU)), dtype=bool)
    real_encontrada = np.zeros(len(reais))
    if len(previstas) == 0 or len(reais) == 0:
        return acertos, real_encontrada

    iou = _iou(reais, previstas)  # (n_reais, n_previstas)
    for k, limiar in enumerate(LIMIARES_IOU):
        pares = np.argwhere(iou >= limiar)
        if len(pares) == 0:
            continue
        pares = pares[np.argsort(-iou[pares[:, 0], pares[:, 1]])]
        pares = pares[np.unique(pares[:, 1], return_index=True)[1]]
        pares = pares[np.argsort(-iou[pares[:, 0], pares[:, 1]])]
        pares = pares[np.unique(pares[:, 0], return_index=True)[1]]
        acertos[pares[:, 1], k] = True
        if k == 0:
            real_encontrada[pares[:, 0]] = confiancas[pares[:, 1]]
    return acertos, real_encontrada


def avaliar(nome: str, pares: list[tuple[Path, Path]]) -> ResultadoModelo:
    detector = DETECTORES[nome]()
    resultado = ResultadoModelo(nome)
    tempo_total = 0.0
    for caminho_imagem, caminho_rotulo in pares:
        imagem = cv2.imread(str(caminho_imagem))
        altura, largura = imagem.shape[:2]
        reais = _ler_rotulos_yolo(caminho_rotulo, largura, altura)

        inicio = time.perf_counter()
        boxes = detector.detectar(imagem)
        tempo_total += time.perf_counter() - inicio

        previstas = np.array([[b.x1, b.y1, b.x2, b.y2] for b in boxes], dtype=float).reshape(-1, 4)
        confiancas = np.array([b.score for b in boxes], dtype=float)
        acertos, real_encontrada = _casar(previstas, confiancas, reais)
        resultado.imagens.append(ResultadoImagem(caminho_imagem, largura, reais, previstas, confiancas, acertos, real_encontrada))
    resultado.ms_por_imagem = tempo_total / len(pares) * 1000
    return resultado


def _contagens_no_limiar(resultado: ResultadoModelo, limiar: float) -> tuple[int, int, int]:
    vp = fp = fn = 0
    for img in resultado.imagens:
        acima = img.confiancas >= limiar
        vp += int(img.acertos[acima, 0].sum())
        fp += int((~img.acertos[acima, 0]).sum())
        fn += int((img.real_encontrada < limiar).sum())
    return vp, fp, fn


def calcular_metricas(resultado: ResultadoModelo, limiar: float) -> dict:
    acertos = np.concatenate([img.acertos for img in resultado.imagens])
    confiancas = np.concatenate([img.confiancas for img in resultado.imagens])
    total_reais = sum(len(img.reais) for img in resultado.imagens)
    saida = ap_per_class(acertos, confiancas, np.zeros(len(confiancas)), np.zeros(total_reais))
    ap, curva_f1, eixo_confianca, precisao_por_recall = saida[5], saida[9], saida[10], saida[11]

    vp, fp, fn = _contagens_no_limiar(resultado, limiar)
    precisao = vp / max(vp + fp, 1)
    recall = vp / max(vp + fn, 1)
    return {
        "modelo": resultado.nome,
        "precisao": precisao,
        "recall": recall,
        "f1": 2 * precisao * recall / max(precisao + recall, 1e-9),
        "map50": float(ap[0, 0]),
        "map50_95": float(ap[0].mean()),
        "vp": vp, "fp": fp, "fn": fn,
        "ms_por_imagem": resultado.ms_por_imagem,
        "limiar_f1_max": float(eixo_confianca[curva_f1[0].argmax()]),
        "curva_pr": precisao_por_recall[0],
    }


def recall_por_tamanho(resultado: ResultadoModelo, limiar: float) -> dict:
    encontradas = {nome: [0, 0] for nome, _, _ in FAIXAS_TAMANHO}
    for img in resultado.imagens:
        larguras = (img.reais[:, 2] - img.reais[:, 0]) / img.largura
        for largura_relativa, conf in zip(larguras, img.real_encontrada):
            for nome, minimo, maximo in FAIXAS_TAMANHO:
                if minimo <= largura_relativa < maximo:
                    encontradas[nome][0] += int(conf >= limiar)
                    encontradas[nome][1] += 1
    return encontradas


def _num(valor: float, casas: int = 3) -> str:
    """Numero com virgula decimal (padrao ABNT)."""
    return f"{valor:.{casas}f}".replace(".", "{,}")


def _latex(texto: str) -> str:
    return texto.replace("%", r"\%").replace("<", "$<$").replace(">", "$>$")


def salvar_tabela_metricas(metricas: list[dict], limiar: float, n_imagens: int, n_placas: int, caminho: Path):
    linhas = "\n".join(
        f"    {m['modelo']} & {_num(m['precisao'])} & {_num(m['recall'])} & {_num(m['f1'])} & "
        f"{_num(m['map50'])} & {_num(m['map50_95'])} & {m['ms_por_imagem']:.0f} \\\\"
        for m in metricas
    )
    caminho.write_text(f"""\\begin{{table}}[htbp]
  \\centering
  \\caption{{Desempenho dos detectores no conjunto de validação imparcial ({n_imagens} imagens, {n_placas} placas). Precisão, recall e F1 no limiar de confiança {_num(limiar, 2)}; tempo por imagem em CPU.}}
  \\label{{tab:comparacao_detectores}}
  \\begin{{tabular}}{{lcccccc}}
    \\toprule
    Modelo & Precisão & Recall & F1 & mAP50 & mAP50-95 & ms/img \\\\
    \\midrule
{linhas}
    \\bottomrule
  \\end{{tabular}}
\\end{{table}}
""", encoding="utf-8")


def salvar_tabela_tamanho(por_modelo: dict, limiar: float, caminho: Path):
    faixas = [nome for nome, _, _ in FAIXAS_TAMANHO]
    totais = next(iter(por_modelo.values()))
    cabecalho = " & ".join(f"{_latex(f)} (n={totais[f][1]})" for f in faixas)
    linhas = "\n".join(
        f"    {modelo} & " + " & ".join(
            _num(100 * c[f][0] / c[f][1], 1) + r"\%" if c[f][1] else "--" for f in faixas) + " \\\\"
        for modelo, c in por_modelo.items()
    )
    caminho.write_text(f"""\\begin{{table}}[htbp]
  \\centering
  \\caption{{Recall por tamanho da placa (largura da placa em relação à largura da imagem), no limiar de confiança {_num(limiar, 2)}.}}
  \\label{{tab:recall_tamanho_placa}}
  \\begin{{tabular}}{{l{'c' * len(faixas)}}}
    \\toprule
    Modelo & {cabecalho} \\\\
    \\midrule
{linhas}
    \\bottomrule
  \\end{{tabular}}
\\end{{table}}
""", encoding="utf-8")


def salvar_curva_pr(metricas: list[dict], caminho: Path):
    fig, eixo = plt.subplots(figsize=(6, 4.5))
    recall = np.linspace(0, 1, 1000)
    for m in metricas:
        eixo.plot(recall, m["curva_pr"], color=CORES[m["modelo"]], linewidth=2,
                  label=f"{m['modelo']} (mAP50 = {m['map50']:.3f})".replace(".", ","))
    eixo.set_xlabel("Recall")
    eixo.set_ylabel("Precisão")
    eixo.set_xlim(0, 1)
    eixo.set_ylim(0, 1.02)
    eixo.grid(alpha=0.3)
    eixo.legend(loc="lower left", fontsize=8)
    fig.tight_layout()
    for extensao in (".pdf", ".png"):
        fig.savefig(caminho.with_suffix(extensao), dpi=200)
    plt.close(fig)


def salvar_matrizes_confusao(metricas: list[dict], limiar: float, caminho: Path):
    fig, eixos = plt.subplots(1, len(metricas), figsize=(3.6 * len(metricas), 3.4))
    for eixo, m in zip(np.atleast_1d(eixos), metricas):
        matriz = np.array([[m["vp"], m["fn"]], [m["fp"], 0]])
        eixo.imshow([[1, 0], [0, 0]], cmap="Blues", vmin=0, vmax=1.6)
        for (i, j), valor in np.ndenumerate(matriz):
            texto = "--" if (i, j) == (1, 1) else str(valor)
            eixo.text(j, i, texto, ha="center", va="center", fontsize=14,
                      color="white" if (i, j) == (0, 0) else "black")
        eixo.set_xticks([0, 1], ["Placa", "Fundo"])
        eixo.set_yticks([0, 1], ["Placa", "Fundo"])
        eixo.set_xlabel("Previsto")
        eixo.set_ylabel("Real")
        eixo.set_title(m["modelo"].replace(" (", "\n("), fontsize=9)
    fig.suptitle(f"Matriz de confusão no limiar {limiar:.2f}".replace(".", ","), fontsize=11)
    fig.tight_layout()
    for extensao in (".pdf", ".png"):
        fig.savefig(caminho.with_suffix(extensao), dpi=200)
    plt.close(fig)


# Erro com sobreposicao entre 0,1 e 0,5: a placa foi achada, mas a caixa nao segue
# o padrao da anotacao (ex.: anotacao inclui a moldura, deteccao so os caracteres).
IOU_CAIXA_FORA_DO_PADRAO = 0.1
TIPOS_ERRO = ("Placa perdida", "Caixa fora do padrão", "Falso positivo")


def classificar_erros(resultado: ResultadoModelo, limiar: float) -> dict[str, list]:
    """Separa os erros no limiar em: placa sem nenhuma deteccao, placa achada com caixa
    fora do padrao da anotacao e deteccao onde nao ha placa. Cada item: (imagem, caixa)."""
    erros = {tipo: [] for tipo in TIPOS_ERRO}
    for img in resultado.imagens:
        acima = img.confiancas >= limiar
        previstas = img.previstas[acima]
        iou = _iou(img.reais, previstas) if len(img.reais) and len(previstas) else np.zeros((len(img.reais), len(previstas)))
        for k, real in enumerate(img.reais):
            if img.real_encontrada[k] >= limiar:
                continue
            fora_do_padrao = iou.shape[1] and iou[k].max() >= IOU_CAIXA_FORA_DO_PADRAO
            erros["Caixa fora do padrão" if fora_do_padrao else "Placa perdida"].append((img, real))
        for j, (prevista, acerto) in enumerate(zip(previstas, img.acertos[acima, 0])):
            if not acerto and (not iou.shape[0] or iou[:, j].max() < IOU_CAIXA_FORA_DO_PADRAO):
                erros["Falso positivo"].append((img, prevista))
    return erros


def salvar_tabela_erros(erros_por_modelo: dict, limiar: float, caminho: Path):
    linhas = "\n".join(
        f"    {modelo} & " + " & ".join(str(len(erros[t])) for t in TIPOS_ERRO) + " \\\\"
        for modelo, erros in erros_por_modelo.items()
    )
    caminho.write_text(f"""\\begin{{table}}[htbp]
  \\centering
  \\caption{{Tipos de erro no limiar de confiança {_num(limiar, 2)}. ``Caixa fora do padrão'': a placa foi encontrada, mas a caixa prevista não segue o padrão da anotação (IoU entre {_num(IOU_CAIXA_FORA_DO_PADRAO, 1)} e {_num(0.5, 1)}).}}
  \\label{{tab:tipos_erro_detectores}}
  \\begin{{tabular}}{{lccc}}
    \\toprule
    Modelo & Placa perdida & Caixa fora do padrão & Falso positivo \\\\
    \\midrule
{linhas}
    \\bottomrule
  \\end{{tabular}}
\\end{{table}}
""", encoding="utf-8")


def _recorte_do_erro(img: ResultadoImagem, caixa: np.ndarray, limiar: float):
    imagem = cv2.imread(str(img.caminho))
    for real in img.reais.astype(int):
        cv2.rectangle(imagem, tuple(real[:2]), tuple(real[2:]), (0, 200, 0), 2)
    for prevista, conf in zip(img.previstas.astype(int), img.confiancas):
        if conf >= limiar:
            cv2.rectangle(imagem, tuple(prevista[:2]), tuple(prevista[2:]), (0, 0, 230), 2)
    # Zoom na regiao do erro, com contexto de 1,5x o tamanho da caixa para cada lado.
    altura, largura = imagem.shape[:2]
    x1, y1, x2, y2 = caixa
    margem = 1.5 * max(x2 - x1, y2 - y1, 40)
    return imagem[int(max(0, y1 - margem)):int(min(altura, y2 + margem)), int(max(0, x1 - margem)):int(min(largura, x2 + margem))]


def salvar_exemplos_erro(resultado: ResultadoModelo, erros: dict, limiar: float, caminho: Path, por_tipo: int = 4):
    """Exemplos de cada tipo de erro, com zoom na regiao do erro."""
    fig, eixos = plt.subplots(len(TIPOS_ERRO), por_tipo, figsize=(2.8 * por_tipo, 2.8 * len(TIPOS_ERRO)))
    for linha, tipo in enumerate(TIPOS_ERRO):
        for coluna in range(por_tipo):
            eixo = eixos[linha, coluna]
            eixo.axis("off")
            if coluna < len(erros[tipo]):
                img, caixa = erros[tipo][coluna]
                eixo.imshow(cv2.cvtColor(_recorte_do_erro(img, caixa, limiar), cv2.COLOR_BGR2RGB))
            if coluna == 0:
                eixo.set_title(f"{tipo} ({len(erros[tipo])})", fontsize=10, loc="left")
    fig.suptitle(f"{resultado.nome}: verde = placa anotada, vermelho = detecção", fontsize=10)
    fig.tight_layout()
    for extensao in (".pdf", ".png"):
        fig.savefig(caminho.with_suffix(extensao), dpi=150)
    plt.close(fig)


def salvar_deteccoes_sem_anotacao(resultados: list[ResultadoModelo], limiar: float, caminho: Path):
    """Detecções acima do limiar sem placa anotada correspondente (falsos positivos ou anotação faltando)."""
    with open(caminho, "w", newline="", encoding="utf-8") as arquivo:
        escritor = csv.writer(arquivo)
        escritor.writerow(["modelo", "imagem", "x1", "y1", "x2", "y2", "confianca"])
        for resultado in resultados:
            for img in resultado.imagens:
                for caixa, conf, acerto in zip(img.previstas, img.confiancas, img.acertos[:, 0]):
                    if conf >= limiar and not acerto:
                        escritor.writerow([resultado.nome, str(img.caminho), *caixa.astype(int), round(float(conf), 4)])


def main():
    parser = argparse.ArgumentParser(description="Compara os detectores de placa num dataset YOLO imparcial")
    parser.add_argument("--dataset", type=Path, nargs="+", required=True, help="Pasta(s) do dataset (com subpastas images/ e labels/)")
    parser.add_argument("--limite", type=int, default=None, help="Amostra aleatória de N imagens")
    parser.add_argument("--semente", type=int, default=42)
    parser.add_argument("--limiar", type=float, default=config.LIMIAR_CONFIANCA_OCR)
    parser.add_argument("--saida", type=Path, default=DIR_SAIDA_PADRAO)
    args = parser.parse_args()

    pares = carregar_dataset(args.dataset, args.limite, args.semente)
    n_placas = sum(len(rotulo.read_text().splitlines()) for _, rotulo in pares)
    print(f"{len(pares)} imagens, {n_placas} placas")
    args.saida.mkdir(parents=True, exist_ok=True)

    resultados = []
    for nome in DETECTORES:
        print(f"Avaliando {nome}...")
        resultados.append(avaliar(nome, pares))

    metricas = [calcular_metricas(r, args.limiar) for r in resultados]
    por_tamanho = {r.nome: recall_por_tamanho(r, args.limiar) for r in resultados}

    salvar_tabela_metricas(metricas, args.limiar, len(pares), n_placas, args.saida / "tabela_comparacao_detectores.tex")
    salvar_tabela_tamanho(por_tamanho, args.limiar, args.saida / "tabela_recall_tamanho_placa.tex")
    salvar_curva_pr(metricas, args.saida / "curva_precisao_recall")
    salvar_matrizes_confusao(metricas, args.limiar, args.saida / "matrizes_confusao")
    erros = {r.nome: classificar_erros(r, args.limiar) for r in resultados}
    salvar_tabela_erros(erros, args.limiar, args.saida / "tabela_tipos_erro.tex")
    for resultado, sufixo in ((resultados[-1], "v2"), (resultados[0], "terceiros")):
        salvar_exemplos_erro(resultado, erros[resultado.nome], args.limiar, args.saida / f"exemplos_erro_{sufixo}")
    salvar_deteccoes_sem_anotacao(resultados, args.limiar, args.saida / "deteccoes_sem_anotacao.csv")

    with open(args.saida / "resumo.csv", "w", newline="", encoding="utf-8") as arquivo:
        colunas = [c for c in metricas[0] if c != "curva_pr"]
        escritor = csv.DictWriter(arquivo, fieldnames=colunas, extrasaction="ignore")
        escritor.writeheader()
        escritor.writerows(metricas)

    for m in metricas:
        print(f"\n{m['modelo']}  ({m['ms_por_imagem']:.0f} ms/img)")
        print(f"  limiar {args.limiar:.2f}: P {m['precisao']:.3f}  R {m['recall']:.3f}  F1 {m['f1']:.3f}  "
              f"(VP {m['vp']}, FP {m['fp']}, FN {m['fn']})")
        print(f"  mAP50 {m['map50']:.3f}  mAP50-95 {m['map50_95']:.3f}  limiar de F1 máximo: {m['limiar_f1_max']:.2f}")
    for modelo, contagens in por_tamanho.items():
        print(f"\nRecall por tamanho, {modelo}: " + ", ".join(
            f"{f}: {e}/{t}" for f, (e, t) in contagens.items()))
    for modelo, erros_modelo in erros.items():
        print(f"Tipos de erro, {modelo}: " + ", ".join(f"{t}: {len(erros_modelo[t])}" for t in TIPOS_ERRO))
    print(f"\nArquivos em {args.saida}")


if __name__ == "__main__":
    main()
