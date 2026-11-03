"""
Gráficos da Metodologia a partir de dados reais do projeto (nenhum valor é digitado à mão,
exceto a largura da placa na bancada medida em 21/10/2026).

    treinamento\\venv\\Scripts\\python.exe -m avaliacao.graficos_metodologia

Gera, em 001_TCC/008_Resultados_Validacao/002_Metodologia/ (PDF vetorial + PNG):
  fig_escala_placas      largura relativa da placa por dataset (explica a falha do v1)
  fig_calibracao         deslocamento em pixels x graus comandados (calibração de 27/10)
  fig_convergencia_p     erro por correção conforme o erro de calibração (lei P real do projeto)
  fig_ensaio_ronda       ronda registrada na bancada: posição, estados, detecções e confirmações
  tabela_ensaio_ronda    tabela LaTeX com os tempos da ronda
"""
import csv
import json
from datetime import datetime
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

from server_cv.controle.controlador_p import ControladorProporcional  # noqa: E402
from server_cv.controle.parametros import parametros_do_config  # noqa: E402
from server_cv.controle.tipos import ErroImagem  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
RESULTADOS = RAIZ / "avaliacao" / "resultados"
SAIDA = RAIZ.parents[0] / "008_Resultados_Validacao" / "002_Metodologia"
LARGURA, ALTURA = 1280, 960
LARGURA_PLACA_BANCADA = 0.36   # medida no quadro da bancada em 21/10/2026 (resumo de 22/10)

plt.rcParams.update({
    "font.family": "serif", "font.serif": ["Times New Roman", "DejaVu Serif"],
    "mathtext.fontset": "cm", "font.size": 10, "axes.titlesize": 10,
    "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 150,
})
VIRGULA = FuncFormatter(lambda v, _: f"{v:g}".replace(".", ","))
PERCENT = FuncFormatter(lambda v, _: f"{v * 100:.0f}%")


def salvar(fig, nome):
    SAIDA.mkdir(parents=True, exist_ok=True)
    fig.savefig(SAIDA / f"{nome}.pdf", bbox_inches="tight")
    fig.savefig(SAIDA / f"{nome}.png", bbox_inches="tight", dpi=200)
    plt.close(fig)
    print("gerado:", nome)


# --- 1. Escala da placa por dataset ---------------------------------------------------------

def larguras_por_origem():
    origem = {"RodoSol-ALPR": [], "Open Images (Roboflow)": []}
    for pasta in ("train", "val"):
        for arquivo in (RAIZ / "data" / "processado" / "labels" / pasta).glob("*.txt"):
            chave = "Open Images (Roboflow)" if arquivo.name.startswith("oi_") else "RodoSol-ALPR"
            for linha in arquivo.read_text().split("\n"):
                partes = linha.split()
                if len(partes) == 5:
                    origem[chave].append(float(partes[3]))
    return {k: np.array(v) for k, v in origem.items()}


def grafico_escala():
    dados = larguras_por_origem()
    fig, ax = plt.subplots(figsize=(6.3, 3.0))
    bins = np.linspace(0, 1, 51)
    cores = {"RodoSol-ALPR": "#2b6cb0", "Open Images (Roboflow)": "#dd6b20"}
    for nome, larguras in dados.items():
        pesos = np.ones_like(larguras) / len(larguras)
        ax.hist(larguras, bins=bins, weights=pesos, alpha=0.6, color=cores[nome],
                label=f"{nome}: {len(larguras)} placas, mediana {np.median(larguras) * 100:.1f}%".replace(".", ","))
    ax.axvline(LARGURA_PLACA_BANCADA, color="black", ls="--", lw=1.2)
    ax.text(LARGURA_PLACA_BANCADA + 0.01, ax.get_ylim()[1] * 0.85, "placa de teste\nna bancada (≈36%)", fontsize=8.5)
    ax.set_xlabel("Largura da placa em relação à largura da imagem")
    ax.set_ylabel("Fração das placas")
    ax.xaxis.set_major_formatter(PERCENT)
    ax.yaxis.set_major_formatter(PERCENT)
    ax.set_xlim(0, 1)
    ax.legend(frameon=False, fontsize=8.5)
    salvar(fig, "fig_escala_placas")
    return {nome: (len(v), float(np.median(v)), float(np.max(v)), float((v > 0.30).mean())) for nome, v in dados.items()}


# --- 2. Calibração ------------------------------------------------------------------------------

def grafico_calibracao():
    arquivo = sorted(RESULTADOS.glob("calibracao_*.json"))[-1]
    cal = json.loads(arquivo.read_text(encoding="utf-8"))
    fig, eixos = plt.subplots(1, 2, figsize=(6.3, 2.7), sharey=False)
    for ax, eixo, cor in zip(eixos, ("base", "topo"), ("#2b6cb0", "#2f855a")):
        medidas = cal[eixo]["medidas"]
        graus = np.array([m["delta_graus"] for m in medidas])
        pixels = np.array([m["deslocamento_px"] for m in medidas])
        g = cal[eixo]["graus_por_pixel"]
        ax.scatter(graus, pixels, color=cor, s=22, zorder=3, label="medidas")
        x = np.linspace(graus.min() * 1.15, graus.max() * 1.15, 10)
        # medir_calibracao.py define g = -Δθ / deslocamento (a placa anda ao contrário do giro)
        ax.plot(x, -x / g, color="gray", lw=1, label=f"$\\hat g$ = {g:+.4f} °/px (mediana)".replace(".", ","))
        ax.axhline(0, color="black", lw=0.5)
        ax.axvline(0, color="black", lw=0.5)
        ax.set_title(f"{eixo.capitalize()} ({len(medidas)} medidas)")
        ax.set_xlabel("Variação comandada (°)")
        ax.set_ylabel("Deslocamento da placa (px)")
        ax.xaxis.set_major_formatter(VIRGULA)
        ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    salvar(fig, "fig_calibracao")
    return cal


# --- 3. Convergência do controle P conforme o erro de calibração ----------------------------------

def grafico_convergencia():
    """
    Placa fixa, eixo da base, câmera parada no início com a placa a 600 px do centro. A cada
    passo: erro em pixels com os graus/pixel REAIS, correção pelo ControladorProporcional do
    projeto (com os graus/pixel ESTIMADOS, zona morta e saturação), câmera anda a correção.
    """
    p = parametros_do_config()
    g_estimado = abs(p.graus_por_pixel_base)
    controlador = ControladorProporcional(p.__class__(**{**p.__dict__, "graus_por_pixel_base": g_estimado}))
    fig, ax = plt.subplots(figsize=(6.3, 3.0))
    for razao, cor in ((0.5, "#718096"), (1.0, "#2b6cb0"), (2.0, "#dd6b20"), (2.8, "#c53030"), (3.2, "#000000")):
        g_real = g_estimado / razao
        erro_px, erros = 600.0, [600.0]
        for _ in range(12):
            correcao = controlador.calcular(ErroImagem(erro_px, 0.0), LARGURA, ALTURA)
            if correcao is None:
                erros.append(erro_px)
                continue
            erro_px -= correcao.delta_base / g_real
            erros.append(erro_px)
        estilo = "--" if razao * p.kp >= 2 else "-"
        ax.plot(range(len(erros)), np.array(erros) / LARGURA, estilo, marker="o", ms=3, color=cor,
                label=fr"$\hat g/g = {razao:g}$  ($K_p\,\hat g/g = {razao * p.kp:.2f}$)".replace(".", ","))
    zona = p.zona_morta
    ax.axhspan(-zona, zona, color="green", alpha=0.12, label=f"zona morta (±{zona * 100:.0f}% da largura)")
    ax.set_xlabel("Correção")
    ax.set_ylabel("Erro horizontal / largura do quadro")
    ax.yaxis.set_major_formatter(PERCENT)
    ax.set_ylim(-0.75, 0.75)
    ax.legend(frameon=False, fontsize=7.5, ncol=2, loc="upper right")
    salvar(fig, "fig_convergencia_p")


# --- 4. Ensaio de bancada: uma ronda registrada -----------------------------------------------------

CORES_ESTADO = {"patrulha": "#ebf4ff", "centralizando": "#fbd38d", "lendo": "#9ae6b4", "aguardando": "#e2e8f0"}


def grafico_ensaio():
    arquivo = sorted(RESULTADOS.glob("ronda_*.csv"))[-1]
    amostras = list(csv.DictReader(arquivo.open(encoding="utf-8")))
    leituras = json.loads(arquivo.with_name(arquivo.stem + "_leituras.json").read_text(encoding="utf-8"))
    inicio = datetime.fromisoformat(leituras["inicio_registro"])
    t = np.array([float(a["t"]) for a in amostras])
    base = np.array([float(a["base"]) for a in amostras])
    topo = np.array([float(a["topo"]) for a in amostras])
    estados = [a["estado"] for a in amostras]

    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(6.3, 4.2), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
    for i in range(len(t) - 1):   # faixas de estado
        ax.axvspan(t[i], t[i + 1], color=CORES_ESTADO.get(estados[i], "white"), lw=0)
    ax.plot(t, base, color="#2b6cb0", lw=1.4, label="base")
    ax.plot(t, topo, color="#2f855a", lw=1.4, label="topo")

    confirmadas = []
    for item in leituras["leituras"]:
        momento = (datetime.fromisoformat(item["horario"]) - inicio).total_seconds()
        if 0 <= momento <= t[-1] + 2:
            confirmadas.append((momento, item))
    for i, (momento, item) in enumerate(sorted(confirmadas, key=lambda c: c[0])):
        ax.axvline(momento, color="black", lw=0.8, ls=":")
        ax.annotate(f"{item['placa']} confirmada ({item['votos']}/5)", xy=(momento, 150 - 13 * i),
                    xytext=(momento + 22, 150 - 13 * i), fontsize=7.5, va="center",
                    arrowprops={"arrowstyle": "-", "lw": 0.6, "color": "black"})
    ax.set_ylabel("Ângulo comandado (°)")
    ax.set_ylim(25, 158)
    legenda = [plt.Line2D([], [], color="#2b6cb0", label="base"), plt.Line2D([], [], color="#2f855a", label="topo")]
    legenda += [Patch(color=c, label=e.capitalize()) for e, c in CORES_ESTADO.items()]
    ax.legend(handles=legenda, frameon=False, fontsize=7.5, ncol=6, loc="lower center", bbox_to_anchor=(0.5, 1.0))

    conf = np.array([float(a["confianca"]) if a["confianca"] else np.nan for a in amostras])
    com_texto = np.array([bool(a["texto"]) and len(a["texto"]) == 7 for a in amostras])
    ax2.scatter(t[com_texto], conf[com_texto], s=6, color="#2b6cb0", label="placa lida (7 caracteres)")
    ax2.scatter(t[~com_texto], conf[~com_texto], s=6, color="#a0aec0", label="caixa sem leitura completa")
    ax2.set_ylabel("Confiança")
    ax2.set_ylim(0.35, 1.0)
    ax2.yaxis.set_major_formatter(VIRGULA)
    ax2.set_xlabel("Tempo desde que o modo automático foi ligado (s)")
    ax2.legend(frameon=False, fontsize=7.5, loc="upper center", ncol=2, bbox_to_anchor=(0.5, 1.25))
    fig.tight_layout()
    salvar(fig, "fig_ensaio_ronda")

    # Tabela: para cada placa confirmada, o primeiro quadro (amostrado) em que o OCR leu essa placa.
    linhas = []
    for momento, item in sorted(confirmadas, key=lambda c: c[0]):
        primeira_leitura = next(float(a["t"]) for a in amostras if a["texto"] == item["placa"])
        linhas.append((item["placa"], primeira_leitura, momento, momento - primeira_leitura, item["votos"],
                       item["confianca"], item["posicao"]))
    duracao = t[-1]
    with open(SAIDA / "tabela_ensaio_ronda.tex", "w", encoding="utf-8") as f:
        f.write("% Gerada por avaliacao/graficos_metodologia.py a partir de " + arquivo.name + "\n")
        f.write("% Tempos em segundos desde que o automático foi ligado; amostragem a cada ~0,4 s.\n")
        f.write("\\begin{tabular}{lcccccc}\n\\toprule\n")
        f.write("Placa & 1ª leitura (s) & Confirmada (s) & Intervalo (s) & Votos & Confiança média & Posição (base, topo) \\\\\n\\midrule\n")
        for placa, primeira, momento, tempo, votos, confianca, pos in linhas:
            f.write(f"{placa} & {primeira:.1f} & {momento:.1f} & {tempo:.1f} & {votos}/5 & {confianca:.2f} & ({pos['base']:g}$^\\circ$, {pos['topo']:g}$^\\circ$) \\\\\n".replace(".", ","))
        f.write("\\bottomrule\n\\end{tabular}\n")
        f.write(f"% Ronda completa (ida e volta) em {duracao:.0f} s.\n")
    print("gerado: tabela_ensaio_ronda.tex")
    return linhas, duracao, arquivo.name


if __name__ == "__main__":
    escala = grafico_escala()
    for nome, (n, mediana, maximo, acima30) in escala.items():
        print(f"  {nome}: n={n} mediana={mediana:.3f} max={maximo:.3f} acima_30%={acima30:.3%}")
    grafico_calibracao()
    grafico_convergencia()
    linhas, duracao, nome = grafico_ensaio()
    print(f"  ronda {nome}: {duracao:.0f} s")
    for linha in linhas:
        print("  ", linha)
