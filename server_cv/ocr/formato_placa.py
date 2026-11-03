import re

# Placas brasileiras de carro tem 7 caracteres:
#   antiga:   LLL NNNN  (ex.: ABC1234)
#   Mercosul: LLL N L NN (ex.: ABC1D23)
# Posicoes 0-2 sao sempre letra, 3, 5 e 6 sempre numero, e a 4 pode ser os dois.
POSICOES_LETRA = (0, 1, 2)
POSICOES_NUMERO = (3, 5, 6)

PADRAO_PLACA = re.compile(r"^[A-Z]{3}[0-9][A-Z0-9][0-9]{2}$")

# Confusoes visuais tipicas do OCR entre letra e numero.
NUMERO_PARA_LETRA = {"0": "O", "1": "I", "2": "Z", "4": "A", "5": "S", "6": "G", "7": "T", "8": "B"}
LETRA_PARA_NUMERO = {"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "Z": "2", "A": "4", "S": "5", "G": "6", "T": "7", "B": "8"}


def corrigir_formato(texto: str) -> str:
    """
    Troca caracteres confundidos pelo OCR conforme a posicao na placa
    (ex.: "0" numa posicao de letra vira "O"). Se o texto nao tiver 7
    caracteres, devolve sem alterar: nao da pra saber qual posicao e qual.
    """
    if len(texto) != 7:
        return texto

    caracteres = list(texto.upper())
    for posicao in POSICOES_LETRA:
        caracteres[posicao] = NUMERO_PARA_LETRA.get(caracteres[posicao], caracteres[posicao])
    for posicao in POSICOES_NUMERO:
        caracteres[posicao] = LETRA_PARA_NUMERO.get(caracteres[posicao], caracteres[posicao])
    return "".join(caracteres)


def e_placa_valida(texto: str) -> bool:
    return bool(PADRAO_PLACA.match(texto))


def normalizar_digitada(texto: str) -> str | None:
    """
    Placa digitada pelo operador (importação da frota, correção no histórico): aceita
    "fbi-5551" ou "FBI 5551". Não troca letra por número: quem digitou é a referência.
    None se não for uma placa válida.
    """
    placa = re.sub(r"[\s\-.]", "", str(texto)).upper()
    return placa if e_placa_valida(placa) else None
