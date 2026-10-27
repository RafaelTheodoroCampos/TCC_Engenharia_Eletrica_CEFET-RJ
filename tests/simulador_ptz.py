"""
Camera PTZ virtual para testar o controle autonomo sem o Pi (fase 3).

Mundo simples: a placa esta num angulo fixo (base_placa, topo_placa). Dada a posicao
atual do PTZ e os graus por pixel "reais" do simulador, calcula onde a placa
apareceria no quadro (caixa em pixels), cortando a caixa na borda quando a placa
esta parcialmente fora, e nada quando esta totalmente fora.

Faz o papel dos dois lados que o ControleAutonomo usa:
- ClientePTZ: mover, mover_relativo, status (com limites 0 a 180, como o Pi)
- PipelinePlacas: aguardar_quadro(apos, timeout), gerando um QuadroProcessado
  por chamada, com o texto da placa (ou leituras com erro, para testar a votacao)

Permite testar: convergencia com graus/pixel estimado diferente do real (robustez
do Kp), placa na borda, placa fora do quadro, placa que some no meio, placa ja lida.
"""


class SimuladorPTZ:

    def __init__(self, base_placa: float, topo_placa: float, graus_por_pixel_real: float,
                 largura: int = 1280, altura: int = 960, texto_placa: str = "LSN4I49"):
        raise NotImplementedError
