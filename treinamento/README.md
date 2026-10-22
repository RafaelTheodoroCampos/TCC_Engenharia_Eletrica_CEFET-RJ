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

## Treino na GPU do Kaggle (forma recomendada)

Na prática, o treino em CPU ficou em ~51 min por época e travou antes de terminar. O treino de
verdade roda no Kaggle (GPU T4/P100 grátis, 30 h por semana, sessões de até 12 h):

1. `python scripts/preparar_open_images.py` baixa o dataset de placas do Open Images/Roboflow
   (o mesmo do modelo de terceiros, CC BY 4.0) e converte para YOLO em `data/processado/`, com
   prefixo `oi_`. Motivo: o RodoSol só tem placa pequena (máx. 13,5% da largura da imagem), e o
   primeiro modelo treinado só nele não detectava a placa grande no quadro, que é o caso do PTZ
   com zoom. No Open Images a mediana é 19% e o máximo, 97%.
2. `python scripts/empacotar_para_kaggle.py` gera `data/kaggle/placas_yolo.zip` (só `train` e
   `val` completos, as duas origens juntas).
3. No Kaggle: **Datasets > New Dataset**, subir o zip, visibilidade **Private** (a licença do
   RodoSol-ALPR proíbe redistribuição).
4. **Code > New Notebook > File > Import Notebook** com `kaggle/treino_kaggle.ipynb`; em Settings,
   ligar GPU e Internet; **Add Input** com o dataset privado.
5. **Save Version > Save & Run All** (roda em segundo plano). Ao terminar, baixar `best.pt` e a
   pasta `runs/` da aba **Output** e colocar numa pasta própria do treino em `models/`
   (ex.: `models/yolo26n_placas_v2/weights/best.pt`), sem sobrescrever os treinos anteriores.
