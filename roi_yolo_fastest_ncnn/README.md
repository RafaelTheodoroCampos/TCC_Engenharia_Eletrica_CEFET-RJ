# Experimento: YOLO-Fastest + NCNN local no Raspberry Pi (ROI da placa)

Teste de viabilidade para rodar detecção de objetos localmente no Raspberry Pi do protótipo
(em vez de depender só de processamento externo), avaliando se dá para usar essa etapa para
localizar a região de interesse (ROI) que alimenta o loop de ajuste automático do PTZ.

## Hardware testado

- Raspberry Pi 3 Model B Rev 1.2 (Cortex-A53 quad-core @ 1.2GHz, 1GB RAM)
- Raspbian GNU/Linux 13 "Trixie", kernel 6.12, **userland 32-bit (armv7l)**
- Testado com o `servo_api` (Flask + streaming de câmera via Picamera2) rodando normalmente
  em paralelo, já que é o cenário real de uso.

## O que foi testado

Modelo **YOLO-Fastest 1.1** (pesos oficiais pré-treinados em COCO, do repositório
[dog-qiuqiu/Yolo-Fastest](https://github.com/dog-qiuqiu/Yolo-Fastest)), rodando via
[NCNN](https://github.com/Tencent/ncnn) (framework de inferência ARM da Tencent).

**Importante**: os pesos usados aqui são os oficiais treinados em COCO — não existe um modelo
pronto treinado especificamente para "placa de veículo". COCO tem classes genéricas (pessoa,
carro, caminhão, ônibus etc.), sem classe de placa. Este teste valida a **viabilidade técnica
do pipeline** (câmera → NCNN → detecção, em loop contínuo, nesse hardware específico), não a
detecção de placas em si. Para detecção de placa de verdade, é necessário treinar/fine-tunar um
modelo num dataset de placas (próximo passo, fora do escopo deste experimento).

## Build

NCNN precisa ser compilado a partir da fonte (não há wheel/pacote pronto para ARM 32-bit):

```bash
git clone --depth 1 https://github.com/Tencent/ncnn.git
cd ncnn && mkdir build && cd build
cmake -DCMAKE_TOOLCHAIN_FILE=../toolchains/pi3.toolchain.cmake \
      -DCMAKE_BUILD_TYPE=Release -DNCNN_BUILD_TESTS=OFF -DNCNN_BUILD_EXAMPLES=OFF \
      -DNCNN_BUILD_TOOLS=OFF -DNCNN_PYTHON=OFF -DNCNN_VULKAN=OFF -DNCNN_OPENMP=ON ..
make -j2   # -j2 e não -j4: com 1GB de RAM, 4 jobs paralelos arrisca OOM
make install
```

O toolchain `pi3.toolchain.cmake` (dentro do próprio repo do ncnn) é essencial — sem ele o
cmake não habilita as flags `-mfpu=neon -mfloat-abi=hard`, e a lib compila sem otimização NEON
(o Pi 3 suporta NEON em 32-bit, só precisa dessas flags explícitas).

Depois de instalado, compilar os programas deste diretório:

```bash
g++ -O3 -o bench src/bench_main.cpp src/YoloDet.cpp -I src -I <ncnn>/install/include/ncnn \
    <ncnn>/install/lib/libncnn.a $(pkg-config --libs --cflags opencv4) -fopenmp

g++ -O3 -o continuous src/continuous.cpp src/YoloDet.cpp -I src -I <ncnn>/install/include/ncnn \
    <ncnn>/install/lib/libncnn.a $(pkg-config --libs --cflags opencv4) -fopenmp
```

Nota: `src/YoloDet.cpp` já está com um pequeno patch em relação ao sample original do
Yolo-Fastest — a API `Extractor::set_num_threads()` foi removida em versões recentes do NCNN;
o número de threads agora é setado via `DNet.opt.num_threads` antes de `load_param()`.

## Uso

```bash
# imagem estatica, N iteracoes, mede FPS/latencia
./bench model/yolo-fastest-1.1.param model/yolo-fastest-1.1.bin model/coco.names imagem.jpg 30

# loop continuo direto do stream MJPEG do servo_api (nao usa a camera diretamente,
# evita conflito de recurso "device busy" com o Picamera2 que ja esta rodando)
./continuous model/yolo-fastest-1.1.param model/yolo-fastest-1.1.bin model/coco.names \
    http://127.0.0.1:5000/video_feed 45
```

## Resultados (com `servo_api` rodando em paralelo)

Testado variando `DNet.opt.num_threads` sobre a mesma imagem estática, 15-30 iterações:

| Threads NCNN | FPS médio | Latência média | Variação (min-max) |
|---|---|---|---|
| 4 | 0,56 FPS | 1794 ms | 915 – 3169 ms |
| 2 | 2,06 FPS | 486 ms | 235 – 1052 ms |
| **1** | **3,54 FPS** | **282 ms** | **181 – 352 ms** (mais estável) |

**Achado contraintuitivo**: menos threads = mais throughput real. Como o `servo_api` já ocupa
~1,6 núcleos sozinho (streaming de câmera), dar 4 threads ao NCNN causa disputa de CPU/troca de
contexto excessiva. Com 1 thread, o NCNN convive melhor com o processo já rodando.

Rodando em loop contínuo (`continuous`, puxando frames ao vivo do stream MJPEG, 1 thread):
**~5 FPS estáveis**, 147 frames processados em 45s.

Referência: o benchmark oficial do README do Yolo-Fastest cita ~16fps/62ms no Pi 3B, mas medido
em **SO 64-bit (arm64)** e sem nenhum outro processo competindo por CPU — não é diretamente
comparável ao nosso cenário (32-bit, `servo_api` rodando junto).

Diagnóstico de hardware durante os testes: `vcgencmd measure_temp` chegou a 79,5°C durante a
compilação do NCNN (`throttled=0x70000`, indicando que já ocorreu throttling/subvoltagem desde
o boot, embora não estivesse throttlando ativamente durante a medição).

### Teste com foto de placa

Foto de uma placa impressa (`LSN4I49`) posicionada na frente da câmera: **0 detecções**, como
esperado — o modelo treinado em COCO não tem classe de placa, e não há carroceria de veículo em
volta da placa impressa para acionar as classes existentes (carro/caminhão/ônibus). Ver
`results/live_result.jpg`.

## Conclusão

- Pipeline câmera → NCNN → detecção funciona de ponta a ponta nesse Raspberry Pi 3 (32-bit),
  em loop contínuo, mesmo dividindo CPU com o `servo_api` já em produção.
- ~3,5-5 FPS é adequado para o caso de uso do TCC (patrulha + ajuste de enquadramento do PTZ,
  não rastreamento contínuo de objeto em movimento).
- **Próximo passo**: treinar/fine-tunar um modelo (YOLO-Fastest ou YOLO-FastestV2) num dataset
  de placas veiculares (ex: Roboflow Universe) para detecção de fato, mantendo o OCR (etapa
  seguinte do pipeline) processado externamente, fora do Pi.
