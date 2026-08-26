from pathlib import Path

DIR_DATA = Path(__file__).resolve().parent.parent.parent / "data"
DIR_BRUTOS = DIR_DATA / "brutos"
DIR_PROCESSADO = DIR_DATA / "processado"


def garantir_estrutura_pastas():
    for divisao in ("train", "val"):
        (DIR_PROCESSADO / "images" / divisao).mkdir(parents=True, exist_ok=True)
        (DIR_PROCESSADO / "labels" / divisao).mkdir(parents=True, exist_ok=True)
    DIR_BRUTOS.mkdir(parents=True, exist_ok=True)


def converter_rodosol_para_yolo():
    """
    RodoSol-ALPR anota cada placa com as 4 coordenadas dos cantos + o texto da
    placa (nao e o formato bbox retangular que o YOLO espera). Essa conversao
    precisa ser escrita depois de inspecionar o dataset de verdade (ainda nao
    recebemos - pedido em analise), pra confirmar o formato exato dos arquivos
    de anotacao antes de implementar o parsing.
    """
    raise NotImplementedError("implementar depois de receber o RodoSol-ALPR")


if __name__ == "__main__":
    garantir_estrutura_pastas()
