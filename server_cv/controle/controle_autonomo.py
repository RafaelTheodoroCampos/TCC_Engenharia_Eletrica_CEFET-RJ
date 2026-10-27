"""
Controle autonomo do PTZ: maquina de estados que acha, centraliza e le a placa.

    PATRULHA --candidata (confianca >= minima, mesmo abaixo do limiar do OCR)--> CENTRALIZANDO
    CENTRALIZANDO --erro dentro da zona morta--> LENDO
    CENTRALIZANDO --perdeu a placa / excedeu correcoes ou tempo--> PATRULHA
    LENDO --votacao com consenso--> CONFIRMADA --registra--> PATRULHA (proximo ponto)
    LENDO --sem consenso / perdeu a placa--> PATRULHA
    Placa ja confirmada ha menos de X minutos: ignorada, a patrulha segue.

Consome o PipelinePlacas (nao roda outro detector) e move pelo ClientePTZ. Roda numa
thread propria; so age quando o ArbitroModo diz AUTOMATICO. Cada passo e "olha e move":
mede num quadro novo, manda uma correcao, espera o servo chegar e um quadro posterior.
"""
from dataclasses import dataclass

from .controlador_p import ControladorProporcional
from .leituras import RegistroLeituras
from .modo import ArbitroModo
from .parametros import ParametrosControle
from .patrulha import RotaPatrulha
from .tipos import Correcao, Estado, LeituraConfirmada, Modo, PontoPatrulha
from .votacao import VotacaoPlaca


@dataclass(frozen=True)
class SituacaoControle:
    """Retrato do controle para a API (GET /controle) e o painel."""

    modo_escolhido: Modo
    modo_efetivo: Modo
    estado: Estado
    segundos_para_retorno: float | None    # pausa do D-pad: quanto falta para voltar ao automatico
    posicao_alvo: PontoPatrulha | None
    ultima_confirmada: LeituraConfirmada | None
    tempo_ignorar_placa_min: float


class ControleAutonomo:

    def __init__(
        self,
        pipeline,                      # PipelinePlacas: aguardar_quadro(apos, timeout)
        cliente_ptz,                   # ClientePTZ: mover, mover_relativo, status
        parametros: ParametrosControle,
        rota: RotaPatrulha,
        controlador: ControladorProporcional,
        registro: RegistroLeituras,
        arbitro: ArbitroModo,
        criar_votacao=None,            # fabrica de VotacaoPlaca (substituivel nos testes)
    ):
        self.pipeline = pipeline
        self.cliente_ptz = cliente_ptz
        self.parametros = parametros
        self.rota = rota
        self.controlador = controlador
        self.registro = registro
        self.arbitro = arbitro
        self.criar_votacao = criar_votacao or (
            lambda: VotacaoPlaca(parametros.votacao_leituras, parametros.votacao_minimo_concordancia)
        )

    # --- Interface publica (usada pela API) ---

    def iniciar(self) -> "ControleAutonomo":
        """Inicia a thread do controle (comeca em MANUAL: nao move nada ate o operador ligar)."""
        raise NotImplementedError

    def parar(self) -> None:
        raise NotImplementedError

    def situacao(self) -> SituacaoControle:
        raise NotImplementedError

    def escolher_modo(self, modo: Modo) -> None:
        """Botao do painel. Ao entrar em AUTOMATICO, retoma a patrulha do ponto mais proximo."""
        raise NotImplementedError

    def comando_manual(self) -> None:
        """Avisado pelas rotas do D-pad: pausa o automatico (ver ArbitroModo)."""
        raise NotImplementedError

    def definir_tempo_ignorar(self, minutos: float) -> None:
        raise NotImplementedError

    def historico(self, limite: int = 20) -> list[LeituraConfirmada]:
        raise NotImplementedError

    # --- Maquina de estados (thread do controle) ---

    def _loop(self) -> None:
        """Enquanto ativo: se o modo efetivo for AUTOMATICO, executa o passo do estado atual."""
        raise NotImplementedError

    def _passo_patrulha(self) -> None:
        """Vai ao proximo ponto da rota, espera o tempo de parada observando quadros novos."""
        raise NotImplementedError

    def _passo_centralizando(self) -> None:
        """Uma correcao proporcional por quadro novo, ate a zona morta, perda ou limite."""
        raise NotImplementedError

    def _passo_lendo(self) -> None:
        """Junta leituras validas na votacao; com consenso, confirma (ou ignora se ja lida)."""
        raise NotImplementedError

    # --- Auxiliares ---

    def _mover(self, correcao: Correcao) -> None:
        """Manda a correcao (so os eixos != 0) e espera o Pi chegar ao alvo (status atual == alvo)."""
        raise NotImplementedError

    def _ir_para(self, ponto: PontoPatrulha) -> None:
        """Movimento absoluto (patrulha) e espera o Pi chegar."""
        raise NotImplementedError

    def _quadro_novo(self):
        """
        Proximo quadro posterior ao ultimo movimento, descartando
        `quadros_descarte_apos_movimento` (atraso do video entre Pi e PC).
        """
        raise NotImplementedError
