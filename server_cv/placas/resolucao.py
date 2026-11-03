"""
Resolução de uma leitura contra a frota de placas recorrentes (etapa "Placa cadastrada?" do
plano de automação).

    DA_FROTA   a leitura é uma placa da frota
    CORRIGIDA  a leitura vira a placa da frota, quando as TRÊS condições valem:
                 1. uma única placa da frota está a exatamente 1 caractere da leitura;
                 2. a troca é visualmente plausível (similaridade.TROCAS_PARECIDAS);
                 3. o OCR leu aquele caractere com pouca certeza (confiança abaixo do limiar).
    A_REVISAR  há placas da frota próximas, mas sem as três condições: registra o que foi lido
               e mostra as sugestões ao operador
    NOVA       nada próximo na frota

Duas carretas reais podem diferir em um caractere (FBI5551 e FBI5557): por isso a correção
automática exige as três condições juntas. Sem a confiança do OCR, nunca corrige sozinho.
"""
from dataclasses import dataclass
from enum import Enum

from .similaridade import posicoes_diferentes, troca_parecida

MAXIMO_SUGESTOES = 3


class SituacaoPlaca(Enum):
    DA_FROTA = "da_frota"
    CORRIGIDA = "corrigida"
    A_REVISAR = "a_revisar"
    NOVA = "nova"


@dataclass(frozen=True)
class Resolucao:
    placa: str                       # o que é registrado
    texto_lido: str                  # o que o OCR (votação) leu
    situacao: SituacaoPlaca
    candidatos: tuple[str, ...] = ()   # placas da frota próximas (sugestões ao operador)


class ResolvedorPlaca:

    def __init__(self, frota, limiar_confianca_caractere: float):
        """`frota`: qualquer objeto com placas() -> set[str] (placas/frota.py)."""
        self.frota = frota
        self.limiar_confianca_caractere = limiar_confianca_caractere

    def resolver(self, texto: str, confiancas=None) -> Resolucao:
        """`confiancas`: certeza do OCR em cada caractere de `texto` (ou None, se não houver)."""
        placas = self.frota.placas()
        if texto in placas:
            return Resolucao(texto, texto, SituacaoPlaca.DA_FROTA)

        a_um_caractere, a_dois_parecidos = [], []
        for placa in placas:
            diferentes = posicoes_diferentes(texto, placa)
            if diferentes is None:
                continue
            if len(diferentes) == 1:
                a_um_caractere.append((placa, diferentes[0]))
            elif len(diferentes) == 2 and all(troca_parecida(texto[i], placa[i]) for i in diferentes):
                a_dois_parecidos.append(placa)

        if len(a_um_caractere) == 1:
            placa, posicao = a_um_caractere[0]
            if troca_parecida(texto[posicao], placa[posicao]) and self._duvidoso(confiancas, posicao):
                return Resolucao(placa, texto, SituacaoPlaca.CORRIGIDA)

        # Sugestões: primeiro as de 1 caractere com troca parecida, depois as demais de 1, depois as de 2.
        a_um_caractere.sort(key=lambda par: (not troca_parecida(texto[par[1]], par[0][par[1]]), par[0]))
        candidatos = tuple([p for p, _ in a_um_caractere] + sorted(a_dois_parecidos))[:MAXIMO_SUGESTOES]
        if candidatos:
            return Resolucao(texto, texto, SituacaoPlaca.A_REVISAR, candidatos)
        return Resolucao(texto, texto, SituacaoPlaca.NOVA)

    def _duvidoso(self, confiancas, posicao: int) -> bool:
        if not confiancas or posicao >= len(confiancas) or confiancas[posicao] is None:
            return False
        return confiancas[posicao] < self.limiar_confianca_caractere
