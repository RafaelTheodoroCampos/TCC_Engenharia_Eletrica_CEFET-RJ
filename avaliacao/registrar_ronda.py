"""
Registra uma ronda do controle autônomo na bancada: a cada ~0,3 s grava a posição do PTZ, o
estado do controle e o que o detector vê. Liga o automático, espera a ronda terminar (estado
AGUARDANDO) e volta ao manual. Usa só a API do painel (não carrega outro detector).

    server_cv\\venv\\Scripts\\python.exe -m avaliacao.registrar_ronda [--duracao 300]

Saída em avaliacao/resultados/: ronda_<data>.csv (amostras) e ronda_<data>_leituras.json.
"""
import argparse
import csv
import json
import time
from datetime import datetime
from pathlib import Path

import requests

PAINEL = "http://127.0.0.1:5001"
RESULTADOS = Path(__file__).resolve().parent / "resultados"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--duracao", type=float, default=300, help="tempo máximo em segundos")
    args = parser.parse_args()

    RESULTADOS.mkdir(exist_ok=True)
    nome = datetime.now().strftime("ronda_%Y-%m-%d_%H%M")
    inicio_registro = datetime.now().astimezone().isoformat(timespec="seconds")
    requests.post(f"{PAINEL}/controle/modo", json={"modo": "automatico"}, timeout=5)
    t0 = time.time()
    amostras = []
    try:
        while time.time() - t0 < args.duracao:
            c = requests.get(f"{PAINEL}/controle", timeout=5).json()
            d = requests.get(f"{PAINEL}/deteccao?recorte=false", timeout=5).json()
            s = requests.get(f"{PAINEL}/status", timeout=5).json()
            amostras.append({
                "t": round(time.time() - t0, 2),
                "base": s["base"]["atual"], "topo": s["topo"]["atual"],
                "estado": c["estado"],
                "confianca": d.get("confianca"), "texto": d.get("texto"),
                "confirmada": (c.get("ultima_confirmada") or {}).get("placa"),
            })
            if c["estado"] == "aguardando" and time.time() - t0 > 30:
                break
            time.sleep(0.3)
    finally:
        requests.post(f"{PAINEL}/controle/modo", json={"modo": "manual"}, timeout=5)

    with open(RESULTADOS / f"{nome}.csv", "w", newline="", encoding="utf-8") as f:
        escritor = csv.DictWriter(f, fieldnames=list(amostras[0]))
        escritor.writeheader()
        escritor.writerows(amostras)
    leituras = requests.get(f"{PAINEL}/leituras", params={"limite": 20}, timeout=5).json()
    leituras["inicio_registro"] = inicio_registro
    (RESULTADOS / f"{nome}_leituras.json").write_text(json.dumps(leituras, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(amostras)} amostras em {amostras[-1]['t']:.0f} s -> {nome}.csv")


if __name__ == "__main__":
    main()
