"""Tipos compartilhados pelo controle autonomo do PTZ."""
from dataclasses import dataclass, field
from enum import Enum


class Modo(Enum):
    MANUAL = "manual"            # so o operador (D-pad) move a camera
    AUTOMATICO = "automatico"    # a maquina de estados move a camera


class Estado(Enum):
    PATRULHA = "patrulha"            # percorrendo a rota, procurando uma placa candidata
    AGUARDANDO = "aguardando"        # parado entre duas rondas, ainda observando o quadro
    CENTRALIZANDO = "centralizando"  # correcao proporcional ate a placa entrar na zona morta
    LENDO = "lendo"                  # parado, juntando leituras do OCR para a votacao
    CONFIRMADA = "confirmada"        # placa confirmada e registrada; volta a patrulha


@dataclass(frozen=True)
class PontoPatrulha:
    """Posicao do PTZ em graus (mesma escala do Pi: 0 a 180)."""

    base: float
    topo: float


@dataclass(frozen=True)
class ErroImagem:
    """Centro da placa menos centro do quadro, em pixels (x para a direita, y para baixo)."""

    x: float
    y: float


@dataclass(frozen=True)
class Correcao:
    """Variacao de angulo a mandar para cada eixo, em graus (POST /<eixo>/relativo)."""

    delta_base: float
    delta_topo: float


@dataclass(frozen=True)
class LeituraConfirmada:
    """Placa confirmada pela votacao: o que vai para o historico (e, no futuro, para o CLP)."""

    placa: str
    horario: float                   # time.time() da confirmacao
    votos: int                       # quantas leituras concordaram
    total_leituras: int              # quantas leituras entraram na votacao
    posicao: PontoPatrulha           # onde o PTZ estava ao confirmar
    leituras: tuple[str, ...] = field(default_factory=tuple)
    confianca: float | None = None   # confianca media do detector nas leituras da votacao
    imagem_jpeg: bytes | None = field(default=None, repr=False)   # zoom digital da placa (recorte ampliado)
    # Resolucao pela frota (placas/resolucao.py): `placa` e o que foi registrado; `texto_lido`,
    # o resultado da votacao (difere de `placa` quando a frota corrigiu a leitura).
    texto_lido: str | None = None
    situacao: str = "nova"           # da_frota | corrigida | a_revisar | nova
    candidatos: tuple[str, ...] = ()   # placas da frota proximas (sugestoes ao operador)
    # Certeza do OCR no caractere mais fraco da placa votada (0 a 1): basta um caractere errado
    # para a placa estar errada. None se o OCR nao informou a certeza.
    certeza_ocr: float | None = None
