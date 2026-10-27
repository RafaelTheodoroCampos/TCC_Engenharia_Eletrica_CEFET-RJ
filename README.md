# TCC - Visão Computacional

Trabalho de Conclusão de Curso em Visão Computacional, desenvolvido para o curso de Engenharia
Elétrica do CEFET-RJ, unidade Nova Friburgo. Protótipo de leitura automática de placas (ALPR)
para uma estação de compressão de gás: câmera PTZ num Raspberry Pi identifica a placa da carreta
e envia o resultado ao CLP da planta.

## Autor

Rafael Theodoro Campos

## Instituição

CEFET-RJ — Unidade Nova Friburgo
Curso de Engenharia Elétrica

## Arquitetura: Pi mínimo, inteligência no servidor

O Raspberry Pi só recebe comandos de movimentação do PTZ e transmite o vídeo da câmera — nenhum
processamento de visão computacional roda nele. Toda a detecção/decisão roda num servidor externo
(PC), que consome o stream de vídeo do Pi pela rede e manda comandos de volta pra ele.

## Estrutura do projeto

```
.
├── raspberry_pi/      # roda NO Pi: API Flask de controle do PTZ + streaming de vídeo
├── server_cv/         # roda no PC: captura, detecção da placa, cliente PTZ e painel web
├── treinamento/       # preparação dos datasets e fine-tuning do detector (GPU do Kaggle)
├── experimentos/      # tentativas avaliadas e descartadas, documentadas
├── data/              # datasets (fora do git)
├── avaliacao/         # validação dos detectores e do OCR (tabelas e figuras do TCC)
├── tests/             # testes automáticos do servidor (rodam sem o Pi)
├── models/            # pesos treinados (fora do git)
└── iniciar_painel.bat # sobe o painel do servidor e abre o navegador
```

Cada pasta tem seu próprio `README.md` com detalhes de setup e execução. Comece por
[`raspberry_pi/README.md`](raspberry_pi/README.md) e [`server_cv/README.md`](server_cv/README.md)
para entender as duas metades do sistema, e por [`treinamento/README.md`](treinamento/README.md)
para o detector de placas.
