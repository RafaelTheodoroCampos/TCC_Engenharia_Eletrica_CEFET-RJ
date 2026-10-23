# treinamento — fine-tuning do detector de placas

Prepara o dataset e treina o detector de placas próprio (YOLO26n, via `ultralytics`). O treino
roda na GPU gratuita do Kaggle; aqui no PC só ficam a preparação e o empacotamento dos dados.

## Estrutura

```
treinamento/
├── kaggle/
│   └── treino_kaggle.ipynb        # treino na GPU do Kaggle + avaliação final no val
└── scripts/
    ├── preparar_dataset.py        # RodoSol-ALPR (4 cantos) -> formato YOLO
    ├── preparar_open_images.py    # baixa as placas do Open Images/Roboflow -> formato YOLO
    └── empacotar_para_kaggle.py   # gera o zip que sobe como dataset privado no Kaggle

data/                              # fora do git (.gitignore)
├── processado/images/{train,val}/ # RodoSol + Open Images (prefixo oi_), formato YOLO
├── processado/labels/{train,val}/
└── kaggle/placas_yolo.zip

models/<treino>/weights/best.pt    # pesos baixados do Kaggle, fora do git
```

## Datasets

| Dataset | Treino | Val | Por que entra |
|---|---|---|---|
| [RodoSol-ALPR](https://github.com/raysonlaroca/rodosol-alpr-dataset) | 4000 | 2000 | Placas brasileiras e Mercosul. Licença só acadêmica e **proíbe redistribuição**: no Kaggle, sempre como dataset privado |
| Open Images/Roboflow ([keremberke/license-plate-object-detection](https://huggingface.co/datasets/keremberke/license-plate-object-detection), CC BY 4.0) | 6176 | 1765 | Variedade de tamanho e ângulo. No RodoSol a placa ocupa no máximo 13,5% da largura da imagem; aqui a mediana é 19% e o máximo, 97% |

Um modelo treinado só no RodoSol (v1) não detectava a placa grande no quadro, que é justamente o
caso do PTZ com zoom. Juntar os dois datasets resolveu isso (v2).

## Passo a passo

```bash
cd treinamento
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt

python scripts/preparar_dataset.py --origem <pasta do RodoSol-ALPR extraído>
python scripts/preparar_open_images.py
python scripts/empacotar_para_kaggle.py
```

No Kaggle:

1. **Datasets > New Dataset**: subir `data/kaggle/placas_yolo.zip` como **Private**.
2. **Code > New Notebook > File > Import Notebook** com `kaggle/treino_kaggle.ipynb`. Em
   Settings, ligar GPU e Internet. Em **Add Input**, adicionar o dataset.
3. **Save Version > Save & Run All**: roda em segundo plano, pode fechar o navegador. Rodar
   célula a célula numa sessão de rascunho perde os arquivos quando a sessão cai.
4. Na aba **Output** da versão, baixar o `best.pt` e salvar em
   `models/<nome_do_treino>/weights/best.pt`, sem sobrescrever os treinos anteriores.

## Treinos

| Treino | Dados | Resultado |
|---|---|---|
| `yolo26n_placas_kaggle` (v1) | RodoSol | mAP50-95 0,930 no val do RodoSol, mas não detecta placa grande no quadro |
| `yolo26n_placas_v2` (v2, em uso) | RodoSol + Open Images | mAP50 0,994 e mAP50-95 0,836 no val combinado (3765 imgs) |

Treinar em CPU (Ryzen 7 3700U) levava ~51 min por época e travava; por isso o treino foi para o
Kaggle.
