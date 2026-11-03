"""
Calibra a correção pela frota com dados: roda o OCR de produção (cct-xs-v2 + correção de
formato) nas placas de carro da divisão "testing" do RodoSol-ALPR e mede, caractere a
caractere, a confiança do OCR nos acertos e nos erros, e quais trocas acontecem de verdade.

    server_cv\\venv\\Scripts\\python.exe -m avaliacao.calibrar_confianca_caractere --origem <pasta do RodoSol>

Saída (fora do Git: contém textos de placas do RodoSol, cuja licença proíbe redistribuição):
  resultados/ocr_rodosol_caracteres.csv     um caractere por linha (posição, real, lido, confiança)
  resultados/ocr_rodosol_calibracao.json    resumo: acerto, trocas observadas e taxas por limiar
"""
import argparse
import collections
import csv
import json
from pathlib import Path

import cv2
import numpy as np

from avaliacao.avaliar_ocr_rodosol import DIR_RESULTADOS, TAMANHO_LOTE, carregar_amostras
from server_cv.ocr.formato_placa import corrigir_formato
from server_cv.ocr.modelos.fast_plate_ocr_global import LeitorPlacaFastPlateOCR

LIMIARES = (0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95, 0.98, 0.99)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--origem", type=Path, required=True)
    parser.add_argument("--limite-por-tipo", type=int, default=None)
    args = parser.parse_args()

    print("Carregando e recortando as placas...")
    amostras = carregar_amostras(args.origem, args.limite_por_tipo)
    print(f"{len(amostras)} placas")
    leitor = LeitorPlacaFastPlateOCR()

    caracteres, placas_ok, mesmo_tamanho = [], 0, 0
    for inicio in range(0, len(amostras), TAMANHO_LOTE):
        lote = amostras[inicio:inicio + TAMANHO_LOTE]
        imagens = [cv2.cvtColor(a.recorte, leitor._conversao_cor) for a in lote]
        for amostra, predicao in zip(lote, leitor.modelo.run(imagens, return_confidence=True)):
            lido = corrigir_formato(predicao.plate or "")
            placas_ok += lido == amostra.texto_real
            if len(lido) != len(amostra.texto_real):
                continue
            mesmo_tamanho += 1
            for posicao, (real, letra, prob) in enumerate(zip(amostra.texto_real, lido, predicao.char_probs)):
                caracteres.append({"placa": amostra.nome, "layout": amostra.layout, "posicao": posicao,
                                   "real": real, "lido": letra, "confianca": float(prob), "acerto": real == letra})

    DIR_RESULTADOS.mkdir(exist_ok=True)
    with open(DIR_RESULTADOS / "ocr_rodosol_caracteres.csv", "w", newline="", encoding="utf-8") as f:
        escritor = csv.DictWriter(f, fieldnames=list(caracteres[0]))
        escritor.writeheader()
        escritor.writerows(caracteres)

    acertos = np.array([c["confianca"] for c in caracteres if c["acerto"]])
    erros = np.array([c["confianca"] for c in caracteres if not c["acerto"]])
    trocas = collections.Counter((c["real"], c["lido"]) for c in caracteres if not c["acerto"])
    por_limiar = [{
        "limiar": limiar,
        "erros_abaixo": float((erros < limiar).mean()) if len(erros) else None,      # erros que o limiar "pega"
        "acertos_abaixo": float((acertos < limiar).mean()),                           # acertos marcados como duvidosos
    } for limiar in LIMIARES]
    resumo = {
        "placas": len(amostras),
        "placa_inteira_correta": placas_ok / len(amostras),
        "placas_com_7_caracteres": mesmo_tamanho,
        "caracteres": len(caracteres),
        "caracteres_errados": int(len(erros)),
        "confianca_acertos": {"mediana": float(np.median(acertos)), "p1": float(np.percentile(acertos, 1)),
                              "p5": float(np.percentile(acertos, 5))},
        "confianca_erros": ({"mediana": float(np.median(erros)), "p95": float(np.percentile(erros, 95)),
                             "max": float(erros.max())} if len(erros) else None),
        "trocas_observadas": [{"real": r, "lido": l, "vezes": n} for (r, l), n in trocas.most_common()],
        "por_limiar": por_limiar,
    }
    (DIR_RESULTADOS / "ocr_rodosol_calibracao.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in resumo.items() if k != "trocas_observadas"}, ensure_ascii=False, indent=2))
    print("trocas:", trocas.most_common(25))


if __name__ == "__main__":
    main()
