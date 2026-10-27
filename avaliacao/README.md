# avaliacao — validação dos detectores e do OCR

Scripts que geram os números, tabelas (LaTeX) e figuras dos Resultados do TCC. Rodam com o venv
do `server_cv`, a partir da raiz do repositório. As saídas vão para `avaliacao/resultados/`
(fora do git: parte delas contém texto de placas do RodoSol, cuja licença proíbe redistribuir).

| Script | O que faz |
|---|---|
| `avaliar_detectores.py` | Compara terceiros, v1 e v2 num dataset YOLO que nenhum viu no treino: precisão, recall, F1, mAP, recall por tamanho da placa, tipos de erro, curva precisão × recall e exemplos de erro |
| `revisar_anotacoes.py` | Corrige anotações faltando num dataset de validação: agrupa as detecções sem anotação dos modelos, gera folhas para revisão visual e aplica as decisões numa cópia do dataset |
| `avaliar_ocr_rodosol.py` | Compara modelos do fast-plate-ocr nas placas de carro do `testing` do RodoSol (texto anotado) |

```bash
server_cv\venv\Scripts\python.exe -m avaliacao.avaliar_detectores --dataset <val> <test> --saida avaliacao\resultados\deteccao
server_cv\venv\Scripts\python.exe -m avaliacao.avaliar_ocr_rodosol --origem <pasta do RodoSol> --limite-por-tipo 100
```

Dataset da validação imparcial e procedimento de correção das anotações:
`001_TCC/004_Datasets/003_Placas_Brasileira_Roboflow/FICHA.md`. Resultados e interpretação:
`001_TCC/008_Resultados_Validacao/`.
