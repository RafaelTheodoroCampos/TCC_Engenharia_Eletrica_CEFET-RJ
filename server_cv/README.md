# server_cv — servidor de processamento externo

Roda no PC (não no Raspberry Pi). O Pi fica só com o controle de servo e o streaming de vídeo
(ver [`raspberry_pi/`](../raspberry_pi/)) — toda a inteligência de visão computacional entra aqui.

## Estrutura

Captura, PTZ, detecção e painel já funcionam; OCR e controle automático ainda são só
interface/esqueleto para as próximas etapas:

| Pasta | Status | O que é |
|---|---|---|
| `captura/` | **Funcional** | `VideoStream` — conecta no `/video_feed` do Pi e gera frames (leitura numa thread própria, ver nota de latência abaixo) |
| `ptz/` | **Funcional** | `ClientePTZ` — cliente da API do Pi: `mover(eixo, angulo)`, `mover_relativo(eixo, delta)`, `status()`. **Regra geral dos limites:** todo movimento do servidor (patrulha, centralização, D-pad) passa por ele, e um comando cujo alvo passaria de `PTZ_BASE_MIN/MAX` ou `PTZ_TOPO_MIN/MAX` é **recusado** (409; a câmera não se move). O controle automático planeja dentro da faixa. O `/status` informa os limites e o D-pad desabilita a seta quando o próximo passo passaria do limite |
| `descoberta_pi.py` | **Funcional** | `resolver_host_do_pi` — tenta o `PI_HOST` do `.env`; se não responder, varre a rede local procurando a porta do Flask do Pi. O IP do Pi é dinâmico (DHCP), então o painel nunca fica preso a um IP desatualizado |
| `roi/` | **Funcional** | `detector.py` (ABC `DetectorROI`) + `tipos.py` (`BoundingBox`) — o contrato. `modelos/` guarda as implementações concretas, uma por arquivo |
| `ocr/` | **Funcional** | `LeitorPlaca` (ABC) + `modelos/fast_plate_ocr_global.py` (`LeitorPlacaFastPlateOCR`, modelo `cct-xs-v2-global` pré-treinado: 96,5% de placas inteiras certas e 8 ms por placa em 200 placas de teste do RodoSol) + `formato_placa.py` (correção letra↔número pela posição na placa brasileira) |
| `reconhecimento.py` | **Funcional** | `ReconhecedorPlaca` — junta detector, limiar de confiança e OCR; devolve uma `LeituraPlaca` por quadro |
| `pipeline.py` | **Funcional** | `PipelinePlacas` — o **único** loop de processamento (captura → detecção → OCR → desenho), numa thread própria. Publica `ultima_leitura` e `quadros_anotados()`; painel, API, controle do PTZ e envio ao CLP são só consumidores, nenhum roda outro detector |
| `placas/` | **Funcional** | Frota de placas recorrentes. `frota.py` (`FrotaPlacas`: importação pelo painel e inclusão pela validação do operador), `similaridade.py` (trocas visualmente parecidas, das confusões reais do OCR em 4000 placas do RodoSol) e `resolucao.py` (`ResolvedorPlaca`: a leitura vira a placa da frota **só** quando há uma única placa a 1 caractere, a troca é parecida e o OCR leu o caractere com certeza abaixo de `FROTA_CONFIANCA_CARACTERE_MAX` (0,9); senão sugere ao operador). Etapa "Placa cadastrada?" do plano de automação |
| `persistencia/` | **Funcional** | `BancoDados` — SQLite (biblioteca padrão) em `BANCO_DADOS_CAMINHO` (`server_cv/dados/harpilogix.db`, fora do Git): histórico, validações e frota sobrevivem a reinícios |
| `visualizacao.py` | **Funcional** | Desenho sobre o vídeo (título, status, caixa, Zoom Digital, FPS), com textos via Pillow para ter acento |
| `controle/` | **Funcional, integrado ao painel (fases 1 a 5)** | Controle autônomo do PTZ: `ControleAutonomo` (máquina de estados patrulha → centralizando → lendo → confirmada; a patrulha anda em **rondas** a cada `PATRULHA_INTERVALO_S` (2 min), parada observando entre elas: grade base × topo em serpentina, ida e volta (cada ponto visto duas vezes), a `PATRULHA_VELOCIDADE_GRAUS_S` e com a detecção ativa também no trajeto), `ControladorProporcional` ("olha e move", com zona morta e saturação; a centralização só traz a placa para a área útil, `CONTROLE_MARGEM_LEITURA` de cada borda, e uma placa além do limite de um eixo é lida onde está), `RotaPatrulha` (grade gerada ou lista manual), `VotacaoPlaca`, `RegistroLeituras` (ignora placa já lida por X minutos), `ArbitroModo` (manual/automático; D-pad pausa, volta após 2 min sem comandos). Parâmetros no `.env` (`CONTROLE_*`, `PATRULHA_*`, `VOTACAO_*`). Consome o `PipelinePlacas` |

### `roi/modelos/` — implementações concretas do detector

| Arquivo | O que é |
|---|---|
| `yolov5_placas_terceiros.py` (`DetectorYoloV5PlacasTerceiros`) | Modelo de placas **de terceiros** (`keremberke/yolov5n-license-plate`, Hugging Face). **Em uso no painel:** teve o melhor resultado na validação imparcial (F1 0,986 contra 0,932 do v2; ver `avaliacao/`) |
| `yolo26n_placas_proprio.py` (`DetectorYolo26nPlacasProprio`) | **Modelo próprio**, mantido para comparação. YOLO26n com fine-tuning na GPU do Kaggle (ver [`treinamento/`](../treinamento/)). Pesos em `models/<treino>/weights/best.pt` (não versionado). **v1** (`yolo26n_placas_kaggle`, só RodoSol-ALPR): mAP50-95 0,930 na validação do RodoSol, mas **nenhuma detecção** com a placa grande no quadro (no RodoSol a placa ocupa no máximo 13,5% da largura). **v2** (`yolo26n_placas_v2`, RodoSol + Open Images): mAP50 0,994 e mAP50-95 0,836 na validação combinada (3765 imgs), e na bancada detecta a placa de 11% a 90% da largura do quadro. ~5 FPS em CPU |

Trocar de detector não exige mudar o resto do sistema, só a implementação de `DetectorROI`
montada em `painel_web/app.py` (`montar_servicos`).

### `painel_web/` — painel de operação e API

Aplicação Flask na porta `PORTA_PAINEL` (5001), usada para operar e demonstrar o sistema.

```
painel_web/
├── __init__.py        criar_app(servicos): monta a aplicação, sem conectar em nada
├── app.py             ponto de entrada: conecta no Pi, carrega os modelos, inicia o pipeline
├── servicos.py        Servicos: dependências das rotas (cliente do Pi, pipeline, limiar)
├── erros.py           todo erro da API em JSON ({"ok": false, "erro": ...}); Pi fora do ar = 502
├── serializacao.py    LeituraPlaca → JSON de /deteccao
├── rotas/
│   ├── ptz.py         POST /<eixo> e /<eixo>/relativo (base, topo), GET /status → repassa ao Pi
│   │                  (comando manual pausa o controle automático por 2 min)
│   ├── deteccao.py    GET /deteccao, /deteccao/recorte.jpg, /video_feed
│   ├── controle.py    GET /controle, POST /controle/modo e /controle/tempo-ignorar,
│   │                  GET /leituras (histórico + resumo da validação), GET /leituras/<id>/imagem.jpg,
│   │                  POST /leituras/<id>/validacao (operador: o modelo acertou? ✗ aceita a placa certa)
│   │                  rotas/frota.py: GET/POST /frota (importação), DELETE /frota/<placa>
│   └── paginas.py     GET / (painel) e /docs (Swagger UI)
├── static/
│   ├── openapi.yaml   especificação da API (conferida pelos testes contra as rotas)
│   ├── css/painel.css
│   ├── js/            painel.js (entrada) · api.js · ptz.js · controle.js · historico.js · log.js
│   └── vendor/        bootstrap/ e swagger-ui/ servidos localmente (a rede da planta pode não ter internet)
└── templates/         index.html (só estrutura) · swagger.html
```

Para uma rota nova: criar a função no blueprint certo (ou num novo, registrado em `criar_app`),
documentar em `static/openapi.yaml` e rodar os testes, que falham se os dois divergirem.

Dois limiares, configuráveis no `.env`: `CONFIANCA_MINIMA_DETECCAO` (0,4: caixas que aparecem no
vídeo) e `LIMIAR_CONFIANCA_OCR` (0,5: só a partir daqui a caixa conta como placa e vai para o OCR,
evitando ler texto de falsos positivos). O 0,5 foi confirmado na validação imparcial (F1 máximo do
v2 em 0,56; ver `avaliacao/`).


## Setup

```bash
cd server_cv
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
pip install --no-deps fast-plate-ocr==1.1.0
copy .env.example .env
# editar .env com o IP atual do Pi (é dinâmico/DHCP, pode mudar)
```

## Rodar

A partir da raiz do repositório (não de dentro de `server_cv/`), porque os módulos usam
imports relativos entre si:

```bash
python -m server_cv.painel_web.app
```

Abre o painel de operação em `http://localhost:5001`. No Windows, `iniciar_painel.bat` (na raiz do
repositório) faz o mesmo e abre o navegador quando o servidor estiver pronto.

## Testes automáticos

Rodam sem o Pi e sem carregar modelos (cliente do Pi e pipeline falsos, em `tests/falsos.py`).
Da raiz do repositório:

```bash
server_cv\venv\Scripts\python.exe -m unittest discover -s tests -t .
```

- `tests/test_api.py`: cada rota, incluindo erros (campo ausente, eixo inválido, Pi fora do ar,
  nenhum quadro processado) e os arquivos estáticos.
- `tests/test_openapi.py`: toda rota da API está no `openapi.yaml` e vice-versa.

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
ptz.mover_relativo("base", 5)
print(ptz.status())  # confirma que o angulo mudou
```

## Pegadinhas resolvidas (documentar se o venv for recriado)

1. **`ModuleNotFoundError: No module named 'pkg_resources'`** — o `yolov5` (pacote antigo, não
   mantido ativamente) ainda depende de `pkg_resources`, removido do `setuptools` a partir da
   versão 81. Por isso o pin `setuptools<81` no `requirements.txt`.
2. **`opencv-python` sobrescrito pelo `opencv-python-headless`** — a `ultralytics` traz a versão
   headless junto, e os dois pacotes instalam no mesmo diretório `cv2`. Se aparecer erro de
   "function is not implemented" no OpenCV:
   `pip uninstall opencv-python-headless opencv-python -y && pip install opencv-python`.
3. **`torch.load` falha com `WeightsUnpickler error`** — o checkpoint do `yolov5n-license-plate`
   é do formato antigo (modelo inteiro serializado via pickle); o PyTorch 2.6+ mudou o padrão de
   `torch.load` para `weights_only=True` por segurança. `roi/modelos/yolov5_placas_terceiros.py`
   troca o `torch.load` por uma versão com `weights_only=False` só durante esse carregamento —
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

## Próximos passos

- Implementar uma classe concreta de `LeitorPlaca` (OCR).
- Controle autônomo do PTZ: implementar as fases 2 a 6 do plano (núcleo puro, máquina de estados com simulador, calibração na bancada, API/painel, sintonia).