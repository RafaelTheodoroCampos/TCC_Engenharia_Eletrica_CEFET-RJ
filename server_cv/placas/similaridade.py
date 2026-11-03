"""
Quão perto uma leitura está de uma placa: as placas têm sempre 7 caracteres, então a
comparação é posição a posição (só substituições). Uma troca conta como "parecida" quando os
dois caracteres se confundem visualmente.

TROCAS_PARECIDAS junta (1) as confusões observadas pelo menos 2 vezes no OCR de produção nas
4000 placas de teste do RodoSol-ALPR (avaliacao/calibrar_confianca_caractere.py, 196 caracteres
errados em 27.972) e (2) pares de formato semelhante na fonte das placas brasileiras.
"""

GRUPOS_PARECIDOS = (
    # observadas no RodoSol-ALPR (vezes): Q-O 61, 2-3 16, O-D 17, M-N 12, B-8 7, Q-D 4, 1-3 4,
    # M-T 3, I-1 3, 8-6 2, V-Y 2, M-F 2, 7-2 2, Q-P 2, I-T 2, F-E 2, D-0 2
    "OQD0", "23", "13", "MN", "B8", "MT", "I1", "86", "VY", "MF", "72", "QP", "IT", "FE",
    # formato semelhante (não observadas na amostra)
    "BE", "BD", "S5", "Z2", "G6", "A4", "T7", "UV", "KX", "HN", "PR", "CG",
)

TROCAS_PARECIDAS = frozenset(
    (a, b) for grupo in GRUPOS_PARECIDOS for a in grupo for b in grupo if a != b
)


def troca_parecida(a: str, b: str) -> bool:
    return (a, b) in TROCAS_PARECIDAS


def posicoes_diferentes(a: str, b: str) -> list[int] | None:
    """Posições em que as placas diferem; None se o tamanho for diferente."""
    if len(a) != len(b):
        return None
    return [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
