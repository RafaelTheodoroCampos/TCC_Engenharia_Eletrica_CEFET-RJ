"""
Medicoes de bancada antes da sintonia do controle (fase 4). Com o painel desligado
(este script abre o proprio pipeline) e a placa de teste visivel no quadro:

1. Graus por pixel de cada eixo: move o eixo +-N graus, mede quanto o centro da
   caixa andou em pixels; repete e tira a media -> GRAUS_POR_PIXEL_BASE / _TOPO.
   Tambem confirma o sinal de cada eixo (para que lado a imagem anda).
2. Atraso: manda um movimento e conta quantos quadros processados passam ate a
   caixa comecar a se mover -> CONTROLE_QUADROS_DESCARTE_APOS_MOVIMENTO.
3. Tempo de parada: depois de chegar a um ponto, quantos quadros ate a placa
   aparecer -> PATRULHA_TEMPO_PARADA_S.

Rodar da raiz do repositorio:
    server_cv\\venv\\Scripts\\python.exe -m avaliacao.medir_calibracao --eixo base --graus 10 --repeticoes 5
"""


def medir_graus_por_pixel(pipeline, cliente_ptz, eixo: str, graus: float, repeticoes: int) -> float:
    raise NotImplementedError


def medir_atraso_em_quadros(pipeline, cliente_ptz, eixo: str, graus: float, repeticoes: int) -> float:
    raise NotImplementedError


def medir_quadros_ate_detectar(pipeline, cliente_ptz, repeticoes: int) -> float:
    raise NotImplementedError


def main():
    raise NotImplementedError


if __name__ == "__main__":
    main()
