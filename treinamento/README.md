# treinamento — fine-tuning do detector de placas

Ambiente separado do `server_cv/` (que roda a aplicação ao vivo). Aqui só vive o processo de
**fine-tuning**: pegar um modelo YOLO já treinado e especializá-lo em placas Mercosul/brasileiras,
usando o [RodoSol-ALPR](https://github.com/raysonlaroca/rodosol-alpr-dataset) (acesso solicitado,
aguardando aprovação) como dataset principal.

Modelo base escolhido: **YOLO26n** (via `ultralytics`) — arquitetura mais recente da Ultralytics,
melhor desempenho em CPU e em objetos pequenos (relevante pra placa distante/parcial), mas ainda
sem checkpoint pronto pra placas — por isso o fine-tuning é necessário.

## Estrutura

```
data/
├── brutos/           # dataset(s) originais, como baixados (RodoSol-ALPR, etc.)
└── processado/        # dataset convertido pro formato YOLO
    ├── images/{train,val}/
    └── labels/{train,val}/   # um .txt por imagem, bbox normalizada (formato YOLO)

models/                 # pesos resultantes do treino (gerado, nao versionado)

treinamento/
├── configs/
│   └── dataset.yaml    # aponta pro data/processado + nome da classe (license_plate)
└── scripts/
    ├── preparar_dataset.py   # organiza/converte o dataset bruto pro formato esperado
    └── treinar.py            # roda o fine-tuning via ultralytics
```

`data/` e `models/` já estavam no `.gitignore` do projeto (datasets e pesos são grandes demais
pra versionar) — só o código em `treinamento/` é rastreado pelo git.

## Status atual

- **Estrutura de pastas**: pronta.
- **`preparar_dataset.py`**: só garante a estrutura de pastas por enquanto. A conversão de verdade
  do RodoSol-ALPR (que anota cada placa pelos 4 cantos + texto, não é bbox retangular direto)
  ainda não foi escrita — precisa inspecionar o dataset real primeiro, assim que o acesso for
  aprovado, pra confirmar o formato exato dos arquivos de anotação.
- **`treinar.py`**: pronto e funcional — wrapper fino em cima do `model.train(...)` da
  `ultralytics`, já apontando pro `dataset.yaml` e salvando os pesos resultantes em `models/`.

## Setup

```bash
cd treinamento
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

## Quando o RodoSol-ALPR chegar

1. Extrair o dataset bruto em `data/brutos/`.
2. Escrever a conversão real em `preparar_dataset.py::converter_rodosol_para_yolo` (formato de
   4 cantos → bbox retangular normalizado, split train/val).
3. Rodar `python scripts/preparar_dataset.py`.
4. Rodar o fine-tuning: `python scripts/treinar.py` (parâmetros como `--epocas`, `--batch` e
   `--tamanho-imagem` são ajustáveis via linha de comando; os padrões já são conservadores pra
   rodar em CPU).
5. Avaliar os pesos resultantes (`models/fine_tuning_placas/weights/best.pt`) e, se forem melhores
   que o modelo atual, plugar em `server_cv/roi/` como uma nova implementação de `DetectorROI`.

## Por que CPU é viável aqui (mas não seria pra treinar do zero)

Fine-tuning parte de um modelo que já sabe reconhecer formas/bordas — precisa de bem menos épocas
e imagens que treinar do zero. Os parâmetros padrão em `treinar.py` (epochs=50, batch=8,
imgsz=640) são um ponto de partida conservador pensado pra essa máquina (AMD Ryzen 7 3700U, sem
GPU dedicada) — ajustar conforme o tamanho real do dataset quando ele chegar.
