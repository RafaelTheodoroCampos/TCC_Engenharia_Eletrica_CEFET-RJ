import cv2

COR_ACCENT = (160, 114, 54)       # azul industrial - mesma cor da pagina web do Pi
COR_TEXTO = (255, 255, 255)
COR_OK = (80, 200, 120)            # verde - placa detectada
COR_BUSCANDO = (190, 190, 190)     # cinza claro - buscando
COR_PRETO = (0, 0, 0)

ALTURA_CABECALHO = 50
TITULO = "TCC - Deteccao Automatica de Placas | Visao Computacional"

LARGURA_RECORTE = 320
ALTURA_RECORTE = 120
MARGEM_RECORTE = 16


def desenhar_cabecalho(frame):
    cv2.rectangle(frame, (0, 0), (frame.shape[1], ALTURA_CABECALHO), COR_ACCENT, -1)
    cv2.putText(frame, TITULO, (16, 33), cv2.FONT_HERSHEY_SIMPLEX, 0.7, COR_TEXTO, 2)


def desenhar_status(frame, tem_deteccao):
    texto = "PLACA DETECTADA" if tem_deteccao else "BUSCANDO..."
    cor = COR_OK if tem_deteccao else COR_BUSCANDO

    largura_texto = cv2.getTextSize(texto, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)[0][0]
    x_texto = frame.shape[1] - largura_texto - 40

    cv2.circle(frame, (x_texto - 16, 25), 7, cor, -1)
    cv2.putText(frame, texto, (x_texto, 33), cv2.FONT_HERSHEY_SIMPLEX, 0.7, cor, 2)


def desenhar_fps(frame, fps):
    texto = f"{fps:.1f} FPS"
    cv2.putText(
        frame, texto, (16, frame.shape[0] - 16),
        cv2.FONT_HERSHEY_SIMPLEX, 0.6, COR_TEXTO, 2,
    )


def desenhar_deteccoes(frame, boxes):
    for box in boxes:
        cv2.rectangle(frame, (box.x1, box.y1), (box.x2, box.y2), COR_OK, 2)

        rotulo = f"{box.classe} {box.score:.0%}"
        (largura_rotulo, altura_rotulo), _ = cv2.getTextSize(
            rotulo, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2
        )
        cv2.rectangle(
            frame,
            (box.x1, box.y1 - altura_rotulo - 12),
            (box.x1 + largura_rotulo + 8, box.y1),
            COR_OK, -1,
        )
        cv2.putText(
            frame, rotulo, (box.x1 + 4, box.y1 - 6),
            cv2.FONT_HERSHEY_SIMPLEX, 0.6, COR_PRETO, 2,
        )


def desenhar_recorte_placa(frame, melhor_box):
    x1 = max(0, melhor_box.x1)
    y1 = max(0, melhor_box.y1)
    x2 = min(frame.shape[1], melhor_box.x2)
    y2 = min(frame.shape[0], melhor_box.y2)

    recorte = frame[y1:y2, x1:x2]
    if recorte.size == 0:
        return

    recorte_ampliado = cv2.resize(recorte, (LARGURA_RECORTE, ALTURA_RECORTE))

    x0 = frame.shape[1] - LARGURA_RECORTE - MARGEM_RECORTE
    y0 = frame.shape[0] - ALTURA_RECORTE - MARGEM_RECORTE

    cv2.rectangle(
        frame,
        (x0 - 4, y0 - 28),
        (x0 + LARGURA_RECORTE + 4, y0 + ALTURA_RECORTE + 4),
        COR_ACCENT, -1,
    )
    cv2.putText(
        frame, "PLACA DETECTADA", (x0, y0 - 8),
        cv2.FONT_HERSHEY_SIMPLEX, 0.5, COR_TEXTO, 1,
    )
    frame[y0:y0 + ALTURA_RECORTE, x0:x0 + LARGURA_RECORTE] = recorte_ampliado


def montar_frame_apresentavel(frame, boxes, fps):
    desenhar_deteccoes(frame, boxes)
    desenhar_cabecalho(frame)
    desenhar_status(frame, tem_deteccao=bool(boxes))
    desenhar_fps(frame, fps)

    if boxes:
        melhor_box = max(boxes, key=lambda box: box.score)
        desenhar_recorte_placa(frame, melhor_box)

    return frame
