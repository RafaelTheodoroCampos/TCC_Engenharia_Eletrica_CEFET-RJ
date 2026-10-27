"""
Correcao das anotacoes faltando no dataset de validacao imparcial.

Etapa "gerar": junta as deteccoes sem anotacao dos detectores (saida de
avaliar_detectores.py), agrupa as que apontam a mesma regiao e monta folhas
numeradas com os recortes para revisao visual.

Etapa "aplicar": le as decisoes da revisao (CSV id,decisao com decisao
"placa" ou "nao") e cria uma copia do dataset com as placas confirmadas
adicionadas aos rotulos. O dataset original nao e alterado.

Rodar a partir da raiz do repositorio:
    server_cv\\venv\\Scripts\\python.exe -m avaliacao.revisar_anotacoes gerar --deteccoes <csv> --saida <pasta>
    server_cv\\venv\\Scripts\\python.exe -m avaliacao.revisar_anotacoes aplicar --candidatos <csv> --decisoes <csv> --destino <pasta>
"""
import argparse
import csv
import shutil
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

from .avaliar_detectores import _iou, _ler_rotulos_yolo

# Deteccoes de modelos diferentes com IoU acima disso sao a mesma regiao.
IOU_MESMA_REGIAO = 0.5
# Candidato que encosta numa placa ja anotada e erro de localizacao, nao anotacao faltando.
IOU_PLACA_ANOTADA = 0.1
RECORTES_POR_FOLHA = 30
COLUNAS_FOLHA = 6
TAMANHO_RECORTE = (240, 160)


def _caminho_rotulo(caminho_imagem: Path) -> Path:
    return Path(*[("labels" if p == "images" else p) for p in caminho_imagem.parts]).with_suffix(".txt")


def agrupar_candidatos(caminho_deteccoes: Path) -> tuple[list[dict], int]:
    por_imagem = defaultdict(list)
    with open(caminho_deteccoes, encoding="utf-8") as arquivo:
        for linha in csv.DictReader(arquivo):
            caixa = np.array([float(linha[k]) for k in ("x1", "y1", "x2", "y2")])
            por_imagem[linha["imagem"]].append((linha["modelo"], caixa, float(linha["confianca"])))

    candidatos, erros_localizacao = [], 0
    for caminho, deteccoes in sorted(por_imagem.items()):
        imagem = cv2.imread(caminho)
        altura, largura = imagem.shape[:2]
        anotadas = _ler_rotulos_yolo(_caminho_rotulo(Path(caminho)), largura, altura)

        grupos = []
        for modelo, caixa, conf in sorted(deteccoes, key=lambda d: -d[2]):
            for grupo in grupos:
                if _iou(caixa[None], np.array([g[1] for g in grupo]).mean(axis=0)[None])[0, 0] >= IOU_MESMA_REGIAO:
                    grupo.append((modelo, caixa, conf))
                    break
            else:
                grupos.append([(modelo, caixa, conf)])

        for grupo in grupos:
            caixa_media = np.array([g[1] for g in grupo]).mean(axis=0)
            if len(anotadas) and _iou(caixa_media[None], anotadas).max() > IOU_PLACA_ANOTADA:
                erros_localizacao += 1
                continue
            candidatos.append({
                "id": len(candidatos) + 1,
                "imagem": caminho,
                "x1": int(caixa_media[0]), "y1": int(caixa_media[1]),
                "x2": int(caixa_media[2]), "y2": int(caixa_media[3]),
                "modelos": "|".join(sorted({g[0] for g in grupo})),
                "confianca_max": round(max(g[2] for g in grupo), 4),
            })
    return candidatos, erros_localizacao


def _recorte_com_contexto(candidato: dict):
    imagem = cv2.imread(candidato["imagem"])
    altura, largura = imagem.shape[:2]
    x1, y1, x2, y2 = (candidato[k] for k in ("x1", "y1", "x2", "y2"))
    margem_x, margem_y = max(20, (x2 - x1)), max(20, (y2 - y1))
    recorte = imagem[max(0, y1 - margem_y):min(altura, y2 + margem_y), max(0, x1 - margem_x):min(largura, x2 + margem_x)].copy()
    cv2.rectangle(recorte, (x1 - max(0, x1 - margem_x), y1 - max(0, y1 - margem_y)),
                  (x2 - max(0, x1 - margem_x), y2 - max(0, y1 - margem_y)), (0, 0, 255), 2)
    recorte = cv2.resize(recorte, TAMANHO_RECORTE)
    cv2.rectangle(recorte, (0, 0), (52, 26), (0, 0, 0), -1)
    cv2.putText(recorte, str(candidato["id"]), (4, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    return recorte


def salvar_folhas(candidatos: list[dict], dir_saida: Path):
    vazio = np.zeros((TAMANHO_RECORTE[1], TAMANHO_RECORTE[0], 3), dtype=np.uint8)
    for inicio in range(0, len(candidatos), RECORTES_POR_FOLHA):
        recortes = [_recorte_com_contexto(c) for c in candidatos[inicio:inicio + RECORTES_POR_FOLHA]]
        recortes += [vazio] * (-len(recortes) % COLUNAS_FOLHA)
        linhas = [np.hstack(recortes[i:i + COLUNAS_FOLHA]) for i in range(0, len(recortes), COLUNAS_FOLHA)]
        cv2.imwrite(str(dir_saida / f"folha_{inicio // RECORTES_POR_FOLHA + 1:02d}.jpg"), np.vstack(linhas))


def aplicar_decisoes(caminho_candidatos: Path, caminho_decisoes: Path, destino: Path):
    with open(caminho_decisoes, encoding="utf-8") as arquivo:
        decisoes = {int(l["id"]): l["decisao"].strip().lower() for l in csv.DictReader(arquivo)}
    with open(caminho_candidatos, encoding="utf-8") as arquivo:
        candidatos = list(csv.DictReader(arquivo))
    faltando = [c["id"] for c in candidatos if int(c["id"]) not in decisoes]
    if faltando:
        raise ValueError(f"Candidatos sem decisao: {faltando}")

    novas_por_imagem = defaultdict(list)
    for c in candidatos:
        if decisoes[int(c["id"])] == "placa":
            novas_por_imagem[c["imagem"]].append([int(c[k]) for k in ("x1", "y1", "x2", "y2")])

    imagens = sorted({Path(c["imagem"]).parent for c in candidatos})
    for dir_imagens in imagens:
        divisao = dir_imagens.parent.name
        (destino / divisao / "images").mkdir(parents=True, exist_ok=True)
        (destino / divisao / "labels").mkdir(parents=True, exist_ok=True)
        for caminho_imagem in sorted(dir_imagens.iterdir()):
            shutil.copy2(caminho_imagem, destino / divisao / "images" / caminho_imagem.name)
            linhas = _caminho_rotulo(caminho_imagem).read_text().strip().splitlines()
            novas = novas_por_imagem.get(str(caminho_imagem), [])
            if novas:
                altura, largura = cv2.imread(str(caminho_imagem)).shape[:2]
                for x1, y1, x2, y2 in novas:
                    linhas.append(f"0 {(x1 + x2) / 2 / largura:.6f} {(y1 + y2) / 2 / altura:.6f} "
                                  f"{(x2 - x1) / largura:.6f} {(y2 - y1) / altura:.6f}")
            (destino / divisao / "labels" / f"{caminho_imagem.stem}.txt").write_text("\n".join(linhas) + "\n")

    confirmadas = sum(len(v) for v in novas_por_imagem.values())
    print(f"{confirmadas} placas adicionadas, {len(candidatos) - confirmadas} candidatos rejeitados. Dataset corrigido em {destino}")


def main():
    parser = argparse.ArgumentParser(description="Correcao de anotacoes faltando no dataset de validacao")
    sub = parser.add_subparsers(dest="etapa", required=True)
    gerar = sub.add_parser("gerar")
    gerar.add_argument("--deteccoes", type=Path, required=True, help="deteccoes_sem_anotacao.csv")
    gerar.add_argument("--saida", type=Path, required=True)
    aplicar = sub.add_parser("aplicar")
    aplicar.add_argument("--candidatos", type=Path, required=True)
    aplicar.add_argument("--decisoes", type=Path, required=True)
    aplicar.add_argument("--destino", type=Path, required=True)
    args = parser.parse_args()

    if args.etapa == "gerar":
        args.saida.mkdir(parents=True, exist_ok=True)
        candidatos, erros_localizacao = agrupar_candidatos(args.deteccoes)
        with open(args.saida / "candidatos.csv", "w", newline="", encoding="utf-8") as arquivo:
            escritor = csv.DictWriter(arquivo, fieldnames=list(candidatos[0]))
            escritor.writeheader()
            escritor.writerows(candidatos)
        salvar_folhas(candidatos, args.saida)
        print(f"{len(candidatos)} candidatos para revisar ({erros_localizacao} descartados por encostar "
              f"em placa ja anotada). Folhas em {args.saida}")
    else:
        aplicar_decisoes(args.candidatos, args.decisoes, args.destino)


if __name__ == "__main__":
    main()
