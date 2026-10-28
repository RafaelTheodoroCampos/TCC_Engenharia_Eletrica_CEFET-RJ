from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Cores em BGR (OpenCV). Os textos usam as mesmas cores convertidas para RGB.
COR_ACCENT = (160, 114, 54)        # azul industrial - mesma cor da pagina
COR_TEXTO = (255, 255, 255)
COR_OK = (80, 200, 120)            # verde - placa identificada
COR_BUSCANDO = (190, 190, 190)     # cinza claro - procurando
COR_ALERTA = (0, 200, 255)         # amarelo - caixa abaixo do limiar do OCR
COR_PRETO = (0, 0, 0)

TITULO = "Visão em Tempo Real"
ROTULO_ZOOM = "Zoom Digital"

# O video tem 1280 px de largura, mas aparece com ~500 px no painel: os textos
# precisam ser grandes para continuarem legiveis depois de reduzidos.
ALTURA_CABECALHO = 64
TAMANHO_TITULO = 30
TAMANHO_ROTULO = 26
TAMANHO_ZOOM = 23

LARGURA_RECORTE = 320
ALTURA_RECORTE = 120
MARGEM_RECORTE = 16

# Fonte da pagina (Segoe UI) para os textos sairem com acento, o que a fonte
# do OpenCV nao suporta. Sem ela, cai na fonte padrao do Pillow.
DIR_FONTES = Path("C:/Windows/Fonts")


@lru_cache(maxsize=None)
def _fonte(tamanho: int, negrito: bool = False):
    arquivo = DIR_FONTES / ("segoeuib.ttf" if negrito else "segoeui.ttf")
    if arquivo.exists():
        return ImageFont.truetype(str(arquivo), tamanho)
    return ImageFont.load_default(size=tamanho)


def _largura(texto: str, fonte) -> int:
    return int(fonte.getlength(texto))


class _Textos:
    """Acumula os textos do quadro para desenha-los de uma vez so com o Pillow."""

    def __init__(self):
        self.itens = []

    def adicionar(self, texto, posicao, fonte, cor_bgr):
        self.itens.append((texto, posicao, fonte, cor_bgr[::-1]))

    def desenhar(self, frame):
        # Converte so o retangulo de cada texto (e nao o quadro inteiro) para o
        # Pillow: o quadro inteiro custava ~38 ms, o que derrubava o FPS.
        altura, largura = frame.shape[:2]
        for texto, (x, y), fonte, cor_rgb in self.itens:
            esq, topo, dir_, base = fonte.getbbox(texto, anchor="lm")
            x1, y1 = max(0, x + esq - 2), max(0, y + topo - 2)
            x2, y2 = min(largura, x + dir_ + 2), min(altura, y + base + 2)
            if x2 <= x1 or y2 <= y1:
                continue
            trecho = Image.fromarray(cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2RGB))
            ImageDraw.Draw(trecho).text((x - x1, y - y1), texto, font=fonte, fill=cor_rgb, anchor="lm")
            frame[y1:y2, x1:x2] = cv2.cvtColor(np.asarray(trecho), cv2.COLOR_RGB2BGR)


def recorte_ampliado_jpeg(recorte, largura: int = LARGURA_RECORTE) -> bytes | None:
    """Zoom digital: recorte da placa ampliado para `largura`, mantendo a proporcao, em JPEG."""
    if recorte is None or recorte.size == 0:
        return None
    escala = largura / recorte.shape[1]
    ampliado = cv2.resize(recorte, None, fx=escala, fy=escala, interpolation=cv2.INTER_CUBIC)
    ok, buffer = cv2.imencode(".jpg", ampliado, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return buffer.tobytes() if ok else None


def desenhar_cabecalho(frame, textos):
    cv2.rectangle(frame, (0, 0), (frame.shape[1], ALTURA_CABECALHO), COR_ACCENT, -1)
    textos.adicionar(TITULO, (18, ALTURA_CABECALHO // 2), _fonte(TAMANHO_TITULO, negrito=True), COR_TEXTO)


def desenhar_status(frame, leitura, textos):
    if leitura.placa_detectada:
        texto, cor = "Placa identificada", COR_OK
    elif leitura.bbox is not None:
        texto, cor = "Confiança baixa", COR_ALERTA
    else:
        texto, cor = "Procurando placa", COR_BUSCANDO

    fonte = _fonte(TAMANHO_TITULO, negrito=True)
    x_texto = frame.shape[1] - _largura(texto, fonte) - 24
    cv2.circle(frame, (x_texto - 20, ALTURA_CABECALHO // 2), 9, cor, -1)
    textos.adicionar(texto, (x_texto, ALTURA_CABECALHO // 2), fonte, cor)


def desenhar_fps(frame, fps, textos):
    textos.adicionar(f"{fps:.1f} FPS", (16, frame.shape[0] - 24), _fonte(TAMANHO_ROTULO, negrito=True), COR_TEXTO)


def desenhar_deteccoes(frame, boxes, textos):
    fonte = _fonte(TAMANHO_ROTULO, negrito=True)
    for box in boxes:
        cv2.rectangle(frame, (box.x1, box.y1), (box.x2, box.y2), COR_OK, 2)

        rotulo = f"Placa {box.score:.0%}"
        altura_rotulo = TAMANHO_ROTULO + 8
        cv2.rectangle(
            frame,
            (box.x1, box.y1 - altura_rotulo),
            (box.x1 + _largura(rotulo, fonte) + 12, box.y1),
            COR_OK, -1,
        )
        textos.adicionar(rotulo, (box.x1 + 6, box.y1 - altura_rotulo // 2), fonte, COR_PRETO)


def desenhar_recorte_placa(frame, leitura, textos):
    recorte_ampliado = cv2.resize(leitura.recorte, (LARGURA_RECORTE, ALTURA_RECORTE))

    x0 = frame.shape[1] - LARGURA_RECORTE - MARGEM_RECORTE
    y0 = frame.shape[0] - ALTURA_RECORTE - MARGEM_RECORTE
    altura_faixa = TAMANHO_ZOOM + 10

    cv2.rectangle(
        frame,
        (x0 - 4, y0 - altura_faixa),
        (x0 + LARGURA_RECORTE + 4, y0 + ALTURA_RECORTE + 4),
        COR_ACCENT, -1,
    )
    textos.adicionar(ROTULO_ZOOM, (x0 + 4, y0 - altura_faixa // 2), _fonte(TAMANHO_ZOOM, negrito=True), COR_TEXTO)
    frame[y0:y0 + ALTURA_RECORTE, x0:x0 + LARGURA_RECORTE] = recorte_ampliado


def montar_frame_apresentavel(frame, boxes, leitura, fps):
    textos = _Textos()
    desenhar_deteccoes(frame, boxes, textos)
    desenhar_cabecalho(frame, textos)
    desenhar_status(frame, leitura, textos)
    desenhar_fps(frame, fps, textos)
    if leitura.placa_detectada:
        desenhar_recorte_placa(frame, leitura, textos)
    textos.desenhar(frame)
    return frame
