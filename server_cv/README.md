# server_cv — servidor de processamento externo

Roda no PC (não no Raspberry Pi). O Pi fica só com o controle de servo e o streaming de vídeo
(`app.py`, `camera_stream.py`, `servo_controller.py`, na raiz do repositório) — toda a
inteligência de visão computacional entra aqui.

## Estrutura

Nesta fase, só duas partes têm implementação de verdade; o resto é interface/esqueleto para as
peças que ainda serão desenvolvidas (ROI, OCR, lógica de controle):

| Pasta | Status | O que é |
|---|---|---|
| `captura/` | **Funcional** | `VideoStream` — conecta no `/video_feed` do Pi e gera frames |
| `ptz/` | **Funcional** | `ClientePTZ` — wrapper dos endpoints existentes do Pi (`/base`, `/topo`, `/status`, etc.) |
| `roi/` | Interface | `DetectorROI` (ABC) + `BoundingBox` — contrato para o futuro detector de placa |
| `ocr/` | Interface | `LeitorPlaca` (ABC) — contrato para a futura leitura da placa recortada |
| `controle/` | Esqueleto | `LoopControle` — orquestra captura → detecção → decisão, com as dependências injetadas; a decisão em si (`_decidir_e_agir`) ainda não está implementada |

## Setup

```bash
cd server_cv
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
# editar .env com o IP atual do Pi (é dinâmico/DHCP, pode mudar)
```

## Rodar

A partir da raiz do repositório (não de dentro de `server_cv/`), porque os módulos usam
imports relativos entre si:

```bash
python -m server_cv.main
```

Isso hoje só valida a parte funcional: conecta no stream de vídeo do Pi e confirma o status
atual do PTZ. Não roda o `LoopControle` de ponta a ponta — isso só faz sentido quando existir
uma implementação real de `DetectorROI` (e depois `LeitorPlaca`) para injetar nele.

## Testar as partes isoladamente

```python
from server_cv import config
from server_cv.captura.video_stream import VideoStream
from server_cv.ptz.cliente_ptz import ClientePTZ

vs = VideoStream(f"{config.PI_BASE_URL}/video_feed")
with vs:
    frame = next(vs.frames())
    print(frame.shape)

ptz = ClientePTZ(config.PI_BASE_URL)
print(ptz.status())
ptz.mover_base_relativo(5)
print(ptz.status())  # confirma que o angulo mudou
```

## Próximos passos (fora do escopo desta estrutura)

- Implementar uma classe concreta de `DetectorROI` (ex.: um modelo YOLO fine-tunado em placas).
- Implementar uma classe concreta de `LeitorPlaca` (OCR).
- Implementar a lógica de `LoopControle._decidir_e_agir`: a partir das detecções, calcular o
  ajuste de pan/tilt (via `ClientePTZ`) para centralizar a placa, e acionar o OCR quando bem
  enquadrada.
