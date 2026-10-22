# server_cv — servidor de processamento externo

Roda no PC (não no Raspberry Pi). O Pi fica só com o controle de servo e o streaming de vídeo
(ver [`raspberry_pi/`](../raspberry_pi/)) — toda a inteligência de visão computacional entra aqui.

## Estrutura

Nesta fase, só duas partes têm implementação de verdade; o resto é interface/esqueleto para as
peças que ainda serão desenvolvidas (ROI, OCR, lógica de controle):

| Pasta | Status | O que é |
|---|---|---|
| `captura/` | **Funcional** | `VideoStream` — conecta no `/video_feed` do Pi e gera frames (leitura numa thread própria, ver nota de latência abaixo) |
| `ptz/` | **Funcional** | `ClientePTZ` — wrapper dos endpoints existentes do Pi (`/base`, `/topo`, `/status`, etc.) |
| `descoberta_pi.py` | **Funcional** | `resolver_host_do_pi` — tenta o `PI_HOST` do `.env`; se não responder, varre a rede local procurando a porta do Flask do Pi. O IP do Pi é dinâmico (DHCP), então `painel_web`/`visualizar_deteccao.py` nunca ficam presos a um IP desatualizado |
| `roi/` | **Parcialmente funcional** | `detector.py` (ABC `DetectorROI`) + `tipos.py` (`BoundingBox`) — o contrato. `modelos/` guarda as implementações concretas, uma por arquivo |
| `ocr/` | Interface | `LeitorPlaca` (ABC) — contrato para a futura leitura da placa recortada |
| `controle/` | Esqueleto | `LoopControle` — orquestra captura → detecção → decisão, com as dependências injetadas; a decisão em si (`_decidir_e_agir`) ainda não está implementada |

### `roi/modelos/` — implementações concretas do detector

| Arquivo | O que é |
|---|---|
| `yolov5_placas_terceiros.py` (`DetectorYoloV5PlacasTerceiros`) | Modelo de placas **de terceiros** (`keremberke/yolov5n-license-plate`, Hugging Face) — não treinado por nós, usado pra validar o pipeline de ponta a ponta (câmera → detecção → bounding box) enquanto não existe um modelo próprio |
| `yolo26n_placas_proprio.py` (`DetectorYolo26nPlacasProprio`) | **Modelo próprio, em uso no painel.** YOLO26n com fine-tuning na GPU do Kaggle (ver [`treinamento/`](../treinamento/)). Pesos em `models/<treino>/weights/best.pt` (não versionado). **v1** (`yolo26n_placas_kaggle`, só RodoSol-ALPR): mAP50-95 0,930 na validação do RodoSol, mas **nenhuma detecção** com a placa grande no quadro (no RodoSol a placa ocupa no máximo 13,5% da largura). **v2** (`yolo26n_placas_v2`, padrão atual, RodoSol + Open Images): mAP50 0,994 e mAP50-95 0,836 na validação combinada (3765 imgs), e na bancada detecta a placa de 11% a 90% da largura do quadro. ~5 FPS em CPU |

Conforme o fine-tuning (ver [`treinamento/`](../treinamento/)) gerar um modelo próprio, ele entra
aqui como um novo arquivo/classe nesta mesma pasta — o resto do sistema não precisa mudar, só
qual implementação de `DetectorROI` é injetada em `painel_web/app.py`.

### `painel_web/` — painel de operação (apresentação)

Aplicação Flask própria do servidor, na porta 5001 — **é o painel real de uso/demonstração**,
substitui a antiga janela OpenCV (`visualizar_deteccao.py`, que ainda existe mas não recebe mais
polimento). Reaproveita o mesmo template visual do Pi (Bootstrap, D-pad, log de comandos):

- `/video_feed`: processa o stream do Pi (detecção + overlay via `visualizacao.py` — cabeçalho,
  status "buscando/placa detectada", FPS, recorte ampliado da placa) e serve o resultado anotado.
- `/base`, `/topo`, `/base/relativo`, `/topo/relativo`, `/status`: repassam pro Pi via
  `ClientePTZ` — o navegador fala só com o servidor.

Rodar: `python -m server_cv.painel_web.app`, depois abrir `http://localhost:5001`.

### `visualizar_deteccao.py` — janela OpenCV (dev only)

Ferramenta de debug rápida sem precisar de navegador. `python -m server_cv.visualizar_deteccao`
abre uma janela ao vivo com a bounding box desenhada sobre o stream do Pi.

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
python -m server_cv.painel_web.app
```

Abre o painel de operação em `http://localhost:5001` — é a forma principal de rodar/demonstrar
o sistema. `LoopControle` (controle automático, sem operador) ainda não está implementado —
isso só faz sentido quando existir uma implementação real de `DetectorROI` mais robusta e de
`LeitorPlaca` para injetar nele.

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

## Pegadinhas resolvidas (documentar se o venv for recriado)

1. **`ModuleNotFoundError: No module named 'pkg_resources'`** — o `yolov5` (pacote antigo, não
   mantido ativamente) ainda depende de `pkg_resources`, removido do `setuptools` a partir da
   versão 81. Por isso o pin `setuptools<81` no `requirements.txt`.
2. **`cv2.imshow` falha com "function is not implemented"** — a `ultralytics` (dependência do
   `yolov5`) traz `opencv-python-headless` junto, que não tem suporte a GUI. Como os dois pacotes
   instalam no mesmo diretório `cv2`, um acaba sobrescrevendo o outro. Se isso voltar a acontecer:
   `pip uninstall opencv-python-headless opencv-python -y && pip install opencv-python`.
3. **`torch.load` falha com `WeightsUnpickler error`** — o checkpoint do `yolov5n-license-plate`
   é do formato antigo (modelo inteiro serializado via pickle); o PyTorch 2.6+ mudou o padrão de
   `torch.load` para `weights_only=True` por segurança. `roi/modelos/yolov5_placas_terceiros.py`
   faz um patch local de `torch.load` forçando `weights_only=False` só para esse carregamento —
   aceitável por ser um checkpoint de origem conhecida (Hugging Face, modelo público e
   documentado), mas **não generalizar esse patch pra outros carregamentos** sem avaliar a origem
   do arquivo.
4. **Latência crescente no stream ao vivo (frames cada vez mais atrasados)** — `cv2.VideoCapture`
   enfileira frames internamente; como a detecção em CPU é mais lenta que a chegada de frames do
   Pi, a fila crescia sem limite. Corrigido fazendo `VideoStream` ler o stream numa thread própria
   que sempre mantém só o frame mais recente (mesmo padrão de `threading.Condition` já usado no
   lado do Pi, em `camera_stream.py`) — um consumidor lento passa a pular frames em vez de
   acumular atraso.
5. **Painel trava para sempre se o Pi reiniciar/perder rede** — `cv2.VideoCapture.read()` às vezes
   não retorna erro quando a conexão morre, só fica bloqueado pra sempre (visto na prática: o
   painel ficou travado depois de reiniciar o `servo_api` no Pi). Corrigido com um watchdog numa
   thread separada em `VideoStream`: se passar `TIMEOUT_SEM_FRAME` (5s) sem nenhum frame novo, ele
   força `cap.release()` de fora pra destravar a leitura, e a reconexão usa backoff exponencial
   (2s → 4s → ... até um teto de 30s) pra nunca martelar o Pi com tentativas continuas.

## Próximos passos (fora do escopo desta estrutura)

- Treinar um modelo de placas próprio (o `DetectorYoloV5PlacasTerceiros` atual usa pesos de
  terceiros, suficiente para validar o pipeline, mas não é uma contribuição do TCC).
- Implementar uma classe concreta de `LeitorPlaca` (OCR).
- Implementar a lógica de `LoopControle._decidir_e_agir`: a partir das detecções, calcular o
  ajuste de pan/tilt (via `ClientePTZ`) para centralizar a placa, e acionar o OCR quando bem
  enquadrada.
