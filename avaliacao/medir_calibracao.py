"""
Medicoes de bancada antes da sintonia do controle (fase 4).

Conversa com o painel em funcionamento pela API (nao carrega outro detector: o PC ja
esta no limite de memoria). Pre-requisitos: painel rodando (Iniciar_Painel_TCC.bat),
controle em MANUAL, lente na distancia focal de uso e a placa de teste visivel,
perto do centro do quadro.

Mede, para cada eixo:
1. Graus por pixel COM SINAL: move +-N graus, mede quanto o centro da placa andou.
   Convencao do controle: positivo se mover o eixo + leva a placa para o lado oposto
   do erro (placa a direita pede base +). -> GRAUS_POR_PIXEL_BASE / _TOPO
2. Atraso depois que o servo chega: quanto tempo ate a deteccao mostrar a placa na
   posicao final -> CONTROLE_QUADROS_DESCARTE_APOS_MOVIMENTO (com o FPS medido).
E sugere PATRULHA_PASSO_GRAUS e PATRULHA_PASSO_TOPO_GRAUS (~70% do campo de visao).

Rodar da raiz do repositorio:
    server_cv\\venv\\Scripts\\python.exe -m avaliacao.medir_calibracao --graus 5 --repeticoes 5
"""
import argparse
import json
import math
import statistics
import time
from datetime import datetime
from pathlib import Path

import requests

DIR_RESULTADOS = Path(__file__).resolve().parent / "resultados"
LARGURA_QUADRO, ALTURA_QUADRO = 1280, 960   # resolucao do video do Pi (camera_stream.py)
EIXO_DA_IMAGEM = {"base": "x", "topo": "y"}
INTERVALO_CONSULTA_S = 0.05
JANELA_ESTABILIZACAO_S = 4.0     # quanto tempo observar depois que o servo chega (>= 4 quadros mesmo a ~1,5 FPS)
TOLERANCIA_ESTAVEL_PX = 8        # perto o bastante da posicao final


class PainelHarpiLogix:
    """Cliente minimo da API do painel (mesmas rotas documentadas em /docs)."""

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")

    def deteccao(self) -> dict:
        resposta = requests.get(f"{self.base_url}/deteccao", params={"recorte": "false"}, timeout=5)
        resposta.raise_for_status()
        return resposta.json()

    def status(self) -> dict:
        resposta = requests.get(f"{self.base_url}/status", timeout=5)
        resposta.raise_for_status()
        return resposta.json()

    def mover_relativo(self, eixo: str, delta: float) -> None:
        resposta = requests.post(f"{self.base_url}/{eixo}/relativo", json={"delta": delta}, timeout=5)
        resposta.raise_for_status()


def _centro(deteccao: dict) -> tuple[float, float] | None:
    caixa = deteccao.get("bbox")
    if not caixa:
        return None
    return (caixa["x1"] + caixa["x2"]) / 2, (caixa["y1"] + caixa["y2"]) / 2


def _instante(deteccao: dict) -> float:
    return datetime.fromisoformat(deteccao["timestamp"]).timestamp()


def aguardar_servo(painel: PainelHarpiLogix, limite_s: float = 5.0) -> float:
    """Espera o Pi chegar ao alvo nos dois eixos; devolve o instante da chegada."""
    fim = time.time() + limite_s
    while time.time() < fim:
        status = painel.status()
        if all(status[e]["atual"] == status[e]["alvo"] for e in ("base", "topo")):
            return time.time()
        time.sleep(INTERVALO_CONSULTA_S)
    raise TimeoutError("o servo nao chegou ao alvo")


def observar(painel: PainelHarpiLogix, duracao_s: float) -> list[tuple[float, float, tuple[float, float]]]:
    """
    Deteccoes novas durante `duracao_s`: (instante de chegada ao script, instante do
    quadro no pipeline, centro da placa). Repeticoes do mesmo quadro sao descartadas.
    """
    amostras, ultimo = [], None
    fim = time.time() + duracao_s
    while time.time() < fim:
        deteccao = painel.deteccao()
        centro = _centro(deteccao)
        if centro is not None and deteccao["timestamp"] != ultimo:
            ultimo = deteccao["timestamp"]
            amostras.append((time.time(), _instante(deteccao), centro))
        time.sleep(INTERVALO_CONSULTA_S)
    return amostras


def medir_movimento(painel: PainelHarpiLogix, eixo: str, delta: float) -> dict:
    """Um movimento: deslocamento da placa em pixels e atraso apos o servo chegar."""
    coordenada = 0 if EIXO_DA_IMAGEM[eixo] == "x" else 1
    antes = observar(painel, 1.0)
    if not antes:
        raise RuntimeError("placa nao detectada antes do movimento: posicione a placa no quadro")
    posicao_antes = statistics.median(a[2][coordenada] for a in antes)

    painel.mover_relativo(eixo, delta)
    chegada = aguardar_servo(painel)
    depois = observar(painel, JANELA_ESTABILIZACAO_S)
    if len(depois) < 4:
        raise RuntimeError("placa perdida depois do movimento: use menos graus ou centralize a placa")
    posicao_final = statistics.median(a[2][coordenada] for a in depois[-4:])

    # Primeiro quadro (do pipeline) ja na posicao final e que continua la.
    estavel_desde = next(
        instante_quadro for i, (_, instante_quadro, _) in enumerate(depois)
        if all(abs(c[coordenada] - posicao_final) <= TOLERANCIA_ESTAVEL_PX for _, _, c in depois[i:])
    )
    return {
        "eixo": eixo,
        "delta_graus": delta,
        "deslocamento_px": posicao_final - posicao_antes,
        "atraso_apos_chegada_s": max(0.0, estavel_desde - chegada),
        "periodo_quadro_s": statistics.median(
            b[1] - a[1] for a, b in zip(depois, depois[1:])
        ),
    }


def calibrar_eixo(painel: PainelHarpiLogix, eixo: str, graus: float, repeticoes: int) -> dict:
    """Alterna +graus e -graus (a camera termina onde comecou) e resume as medidas."""
    medidas = []
    for i in range(repeticoes):
        delta = graus if i % 2 == 0 else -graus
        medida = medir_movimento(painel, eixo, delta)
        medidas.append(medida)
        print(f"  {eixo} {delta:+.1f} grau: {medida['deslocamento_px']:+.1f} px, "
              f"atraso apos chegar {medida['atraso_apos_chegada_s'] * 1000:.0f} ms")
    if repeticoes % 2:
        painel.mover_relativo(eixo, -graus)   # volta a posicao inicial
        aguardar_servo(painel)

    # Sinal da convencao: placa a direita (x > 0) pede base +; ao mover +, a placa
    # tem de andar para o centro (deslocamento negativo) -> graus/pixel positivo.
    graus_por_pixel = [-m["delta_graus"] / m["deslocamento_px"] for m in medidas if m["deslocamento_px"]]
    return {
        "eixo": eixo,
        "graus_por_pixel": statistics.median(graus_por_pixel),
        "graus_por_pixel_desvio": statistics.pstdev(graus_por_pixel),
        "atraso_apos_chegada_s": statistics.median(m["atraso_apos_chegada_s"] for m in medidas),
        "periodo_quadro_s": statistics.median(m["periodo_quadro_s"] for m in medidas),
        "medidas": medidas,
    }


def sugerir_parametros(base: dict, topo: dict) -> dict:
    periodo = statistics.mean([base["periodo_quadro_s"], topo["periodo_quadro_s"]])
    atraso = max(base["atraso_apos_chegada_s"], topo["atraso_apos_chegada_s"])
    campo_visao_h = abs(base["graus_por_pixel"]) * LARGURA_QUADRO
    return {
        "GRAUS_POR_PIXEL_BASE": round(base["graus_por_pixel"], 5),
        "GRAUS_POR_PIXEL_TOPO": round(topo["graus_por_pixel"], 5),
        "CONTROLE_QUADROS_DESCARTE_APOS_MOVIMENTO": max(1, math.ceil(atraso / periodo)),
        "PATRULHA_PASSO_GRAUS": round(0.7 * campo_visao_h, 1),
        "PATRULHA_PASSO_TOPO_GRAUS": round(0.7 * abs(topo["graus_por_pixel"]) * ALTURA_QUADRO, 1),
        # Parar o atraso + ~4 quadros em cada ponto, para a deteccao ter tempo de ver a placa.
        "PATRULHA_TEMPO_PARADA_S": round(atraso + 4 * periodo, 2),
        "_campo_de_visao_horizontal_graus": round(campo_visao_h, 1),
        "_campo_de_visao_vertical_graus": round(abs(topo["graus_por_pixel"]) * ALTURA_QUADRO, 1),
        "_fps_pipeline": round(1 / periodo, 1),
    }


def main():
    parser = argparse.ArgumentParser(description="Calibracao do controle autonomo do PTZ")
    parser.add_argument("--painel", default="http://127.0.0.1:5001")
    parser.add_argument("--graus", type=float, default=5.0, help="tamanho de cada movimento de teste")
    parser.add_argument("--repeticoes", type=int, default=5)
    parser.add_argument("--eixos", nargs="+", default=["base", "topo"], choices=["base", "topo"])
    args = parser.parse_args()

    painel = PainelHarpiLogix(args.painel)
    resultados = {}
    for eixo in args.eixos:
        print(f"Calibrando {eixo}...")
        resultados[eixo] = calibrar_eixo(painel, eixo, args.graus, args.repeticoes)

    if {"base", "topo"} <= resultados.keys():
        sugestao = sugerir_parametros(resultados["base"], resultados["topo"])
        resultados["sugestao"] = sugestao
        print("\nSugestao para o .env:")
        for chave, valor in sugestao.items():
            print(f"  {'# ' if chave.startswith('_') else ''}{chave.lstrip('_')}={valor}")

    DIR_RESULTADOS.mkdir(parents=True, exist_ok=True)
    caminho = DIR_RESULTADOS / f"calibracao_{datetime.now():%Y-%m-%d_%H%M}.json"
    caminho.write_text(json.dumps(resultados, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nResultados em {caminho}")


if __name__ == "__main__":
    main()
