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
├── raspberry_pi/     # roda NO Pi: API Flask de controle do PTZ + streaming de vídeo
├── server_cv/        # roda no servidor externo: captura, deteccão de ROI, controle do PTZ
├── treinamento/       # pipeline de fine-tuning de um detector de placas proprio
├── experimentos/       # tentativas ja avaliadas e descartadas, documentadas
├── data/               # datasets (nao versionado - ver .gitignore)
└── models/             # pesos treinados (nao versionado - ver .gitignore)
```

Cada pasta tem seu próprio `README.md` com detalhes de setup e execução — comece por
[`raspberry_pi/README.md`](raspberry_pi/README.md) e [`server_cv/README.md`](server_cv/README.md)
pra entender as duas metades do sistema.
