"""
Controle autonomo do PTZ: maquina de estados que acha, centraliza e le a placa.

    PATRULHA --candidata (confianca >= minima, mesmo abaixo do limiar do OCR)--> CENTRALIZANDO
    PATRULHA --chegou a ponta da varredura (fim da ronda)--> AGUARDANDO
    AGUARDANDO --passou o intervalo entre rondas--> PATRULHA (proxima ronda)
    AGUARDANDO --candidata no quadro (continua observando parado)--> CENTRALIZANDO
    CENTRALIZANDO --erro dentro da zona morta--> LENDO
    CENTRALIZANDO --perdeu a placa / excedeu correcoes ou tempo--> PATRULHA
    LENDO --votacao com consenso--> CONFIRMADA --registra--> PATRULHA (proximo ponto)
    LENDO --placa saiu da zona morta--> CENTRALIZANDO
    LENDO --sem consenso / perdeu a placa--> PATRULHA
    Placa ja confirmada ha menos de X minutos: ignorada, a patrulha segue.

Consome o PipelinePlacas (nao roda outro detector) e move pelo ClientePTZ. Roda numa
thread propria; so age quando o ArbitroModo diz AUTOMATICO. Cada passo e "olha e move":
mede num quadro novo, manda uma correcao, espera o servo chegar e um quadro posterior.

Cada chamada de executar_passo() faz uma acao curta (um movimento ou uma observacao),
para um comando do D-pad ser atendido logo. Relogio e espera sao injetaveis: os testes
rodam com o simulador em tempo virtual (tests/simulador_ptz.py).
"""
import logging
import threading
import time
from dataclasses import dataclass

from .controlador_p import ControladorProporcional
from .geometria import erro_em_pixels
from ..visualizacao import reduzir_jpeg
from .leituras import RegistroLeituras, RegistroPlaca
from .modo import ArbitroModo
from .parametros import ParametrosControle
from .patrulha import RotaPatrulha
from .tipos import Correcao, Estado, LeituraConfirmada, Modo, PontoPatrulha
from .votacao import VotacaoPlaca

logger = logging.getLogger(__name__)

INTERVALO_OCIOSO_S = 0.2          # espera entre verificacoes em modo manual
INTERVALO_STATUS_SERVO_S = 0.05   # consulta ao Pi enquanto o servo anda
TEMPO_MAXIMO_SERVO_S = 4.0        # 180 graus a 100 graus/s = 1,8 s; folga para a rede
TEMPO_MAXIMO_QUADRO_S = 2.0       # sem quadro novo nesse tempo = problema no video
ESPERA_APOS_ERRO_S = 1.0          # Pi ou video fora do ar: tenta de novo depois
LEITURAS_POR_VOTO = 3             # ate 3x mais quadros que votos antes de desistir de ler
MINIMO_QUADROS_POR_PONTO = 2      # quadros novos observados em cada ponto da patrulha
LIMITE_EXTRA_PARADA_S = 6.0       # parada maxima = tempo configurado + isso (video lento ou parado)


@dataclass(frozen=True)
class SituacaoControle:
    """Retrato do controle para a API (GET /controle) e o painel."""

    modo_escolhido: Modo
    modo_efetivo: Modo
    estado: Estado
    segundos_para_retorno: float | None    # pausa do D-pad: quanto falta para voltar ao automatico
    segundos_para_proxima_ronda: float | None   # parado entre rondas: quanto falta para a proxima
    posicao_alvo: PontoPatrulha | None
    ultima_confirmada: LeituraConfirmada | None
    tempo_ignorar_placa_min: float


class ControleAutonomo:

    def __init__(
        self,
        pipeline,                      # PipelinePlacas: aguardar_quadro(apos, timeout), numero_atual
        cliente_ptz,                   # ClientePTZ: mover, mover_relativo, status
        parametros: ParametrosControle,
        rota: RotaPatrulha,
        controlador: ControladorProporcional,
        registro: RegistroLeituras,
        arbitro: ArbitroModo,
        criar_votacao=None,            # fabrica de VotacaoPlaca (substituivel nos testes)
        relogio=time.time,
        dormir=time.sleep,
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
        self.relogio = relogio
        self.dormir = dormir

        self.estado = Estado.PATRULHA
        self.posicao_alvo: PontoPatrulha | None = None
        self.ultima_confirmada: LeituraConfirmada | None = None
        self._estava_em_automatico = False
        self._proxima_ronda_em: float | None = None   # instante da proxima ronda (parado ate la)
        self._pontos_na_ronda = 0
        self._marcador_quadro = 0      # proxima medida tem de vir de um quadro com numero maior
        self._thread = None
        self._ativo = False
        self._iniciar_tentativa()

    # --- Interface publica (usada pela API) ---

    def iniciar(self) -> "ControleAutonomo":
        """Inicia a thread do controle (comeca em MANUAL: nao move nada ate o operador ligar)."""
        self._ativo = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return self

    def parar(self) -> None:
        self._ativo = False
        if self._thread is not None:
            self._thread.join(timeout=5)

    def situacao(self) -> SituacaoControle:
        agora = self.relogio()
        return SituacaoControle(
            modo_escolhido=self.arbitro.escolhido,
            modo_efetivo=self.arbitro.modo_efetivo(agora),
            estado=self.estado,
            segundos_para_retorno=self.arbitro.segundos_para_retorno(agora),
            segundos_para_proxima_ronda=(
                max(0.0, self._proxima_ronda_em - agora)
                if self.estado is Estado.AGUARDANDO and self._proxima_ronda_em is not None else None
            ),
            posicao_alvo=self.posicao_alvo,
            ultima_confirmada=self.ultima_confirmada,
            tempo_ignorar_placa_min=self.registro.tempo_ignorar_min,
        )

    def escolher_modo(self, modo: Modo) -> None:
        """Botao do painel. Ao entrar em AUTOMATICO, retoma a patrulha do ponto mais proximo."""
        self.arbitro.escolher(modo)

    def comando_manual(self) -> None:
        """Avisado pelas rotas do D-pad: pausa o automatico (ver ArbitroModo)."""
        self.arbitro.comando_manual(self.relogio())

    def definir_tempo_ignorar(self, minutos: float) -> None:
        self.registro.definir_tempo_ignorar(minutos)

    def historico(self, limite: int = 20) -> list[RegistroPlaca]:
        return self.registro.historico(limite)

    # --- Maquina de estados ---

    def executar_passo(self) -> None:
        """Uma acao curta do estado atual (ou nada, se o modo efetivo for MANUAL)."""
        if self.arbitro.modo_efetivo(self.relogio()) is Modo.MANUAL:
            self._estava_em_automatico = False
            self.dormir(INTERVALO_OCIOSO_S)
            return

        if not self._estava_em_automatico:
            # Acabou de entrar (ou voltar) ao automatico: o operador pode ter movido a camera.
            # Comeca uma ronda nova na hora, do ponto mais proximo.
            self._estava_em_automatico = True
            self._proxima_ronda_em = None
            self._pontos_na_ronda = 0
            self._voltar_a_patrulha(avancar=False)

        {
            Estado.PATRULHA: self._passo_patrulha,
            Estado.AGUARDANDO: self._passo_aguardando,
            Estado.CENTRALIZANDO: self._passo_centralizando,
            Estado.LENDO: self._passo_lendo,
            Estado.CONFIRMADA: lambda: self._voltar_a_patrulha(avancar=True),
        }[self.estado]()

    def _loop(self) -> None:
        while self._ativo:
            try:
                self.executar_passo()
            except Exception:
                # Pi desligado, video caiu: o controle nao pode morrer, so esperar e tentar de novo.
                logger.exception("Falha no controle autonomo; tentando de novo")
                self.dormir(ESPERA_APOS_ERRO_S)

    def _passo_patrulha(self) -> None:
        """
        Vai ao proximo ponto da rota e espera o tempo de parada observando quadros novos.
        Ao chegar a uma ponta depois de passar por pelo menos dois pontos, a ronda acabou:
        fica AGUARDANDO o intervalo entre rondas.
        """
        self._ir_para(self.rota.proximo())
        self._pontos_na_ronda += 1
        # A parada dura o tempo configurado E pelo menos MINIMO_QUADROS_POR_PONTO quadros
        # novos: com o pipeline lento, so o tempo nao basta (a camera passava pela placa sem
        # ver nenhum quadro posterior ao movimento). O limite evita ficar preso sem video.
        inicio, quadros_vistos = self.relogio(), 0
        limite = inicio + self.parametros.patrulha_tempo_parada_s + LIMITE_EXTRA_PARADA_S
        while self.relogio() < limite and (
            self.relogio() - inicio < self.parametros.patrulha_tempo_parada_s
            or quadros_vistos < MINIMO_QUADROS_POR_PONTO
        ):
            if self.arbitro.modo_efetivo(self.relogio()) is Modo.MANUAL:
                return
            quadro = self._quadro_novo()
            if quadro is None:
                continue
            quadros_vistos += 1
            if self._e_candidata(quadro.leitura):
                self._iniciar_tentativa()
                self.estado = Estado.CENTRALIZANDO
                return

        if self.rota.em_uma_ponta and (self._pontos_na_ronda >= 2 or len(self.rota.pontos) == 1):
            self._proxima_ronda_em = self.relogio() + self.parametros.patrulha_intervalo_s
            self.estado = Estado.AGUARDANDO

    def _passo_aguardando(self) -> None:
        """Parado entre rondas: observa um quadro; no fim do intervalo, comeca a proxima ronda."""
        if self.relogio() >= self._proxima_ronda_em:
            self._proxima_ronda_em = None
            self._pontos_na_ronda = 0
            self.estado = Estado.PATRULHA
            return
        self._observar_candidata()

    def _observar_candidata(self) -> bool:
        """Olha um quadro novo; se houver placa candidata, passa a CENTRALIZANDO."""
        quadro = self._quadro_novo()
        if quadro is not None and self._e_candidata(quadro.leitura):
            self._iniciar_tentativa()
            self.estado = Estado.CENTRALIZANDO
            return True
        return False

    def _passo_centralizando(self) -> None:
        """Uma correcao proporcional por quadro novo, ate a zona morta, perda ou limite."""
        quadro = self._quadro_com_placa()
        if quadro is None:
            return
        if self._ja_lida(quadro.leitura):
            self._voltar_a_patrulha(avancar=True)
            return

        erro = erro_em_pixels(quadro.leitura.bbox, quadro.largura, quadro.altura)
        correcao = self.controlador.calcular(erro, quadro.largura, quadro.altura)
        if correcao is None:
            self.estado = Estado.LENDO
            self._votacao = self.criar_votacao()
            self._confiancas = []
            self._quadros_lendo = 0
            return

        tempo_esgotado = self.relogio() - self._inicio_tentativa > self.parametros.tempo_maximo_centralizar_s
        if self._correcoes >= self.parametros.max_correcoes or tempo_esgotado:
            self._voltar_a_patrulha(avancar=True)
            return
        self._mover(correcao)
        self._correcoes += 1

    def _passo_lendo(self) -> None:
        """Junta leituras validas na votacao; com consenso, confirma (ou ignora se ja lida)."""
        quadro = self._quadro_com_placa()
        if quadro is None:
            return
        leitura = quadro.leitura

        # A placa saiu do centro (carreta ainda se mexendo): volta a centralizar.
        erro = erro_em_pixels(leitura.bbox, quadro.largura, quadro.altura)
        if self.controlador.calcular(erro, quadro.largura, quadro.altura) is not None:
            self.estado = Estado.CENTRALIZANDO
            return

        self._quadros_lendo += 1
        if leitura.placa_detectada and leitura.texto and leitura.formato_valido:
            self._votacao.adicionar(leitura.texto)
            self._confiancas.append(leitura.bbox.score)

        if self._votacao.completa:
            resultado = self._votacao.resultado()
            if resultado is not None:
                self._confirmar(*resultado)
            else:
                self._voltar_a_patrulha(avancar=True)
        elif self._quadros_lendo >= LEITURAS_POR_VOTO * self._votacao.total_leituras:
            self._voltar_a_patrulha(avancar=True)   # leituras validas insuficientes

    # --- Auxiliares ---

    def _confirmar(self, placa: str, votos: int) -> None:
        agora = self.relogio()
        if self.registro.deve_ignorar(placa, agora):
            self._voltar_a_patrulha(avancar=True)
            return
        quadro_anotado = getattr(self.pipeline, "ultimo_quadro_anotado", None)
        self.ultima_confirmada = LeituraConfirmada(
            placa=placa,
            horario=agora,
            votos=votos,
            total_leituras=len(self._votacao.leituras),
            posicao=self.posicao_alvo,
            leituras=tuple(self._votacao.leituras),
            confianca=sum(self._confiancas) / len(self._confiancas) if self._confiancas else None,
            imagem_jpeg=reduzir_jpeg(quadro_anotado) if quadro_anotado else None,
        )
        self.registro.registrar(self.ultima_confirmada)
        logger.info("Placa confirmada: %s (%d/%d)", placa, votos, len(self._votacao.leituras))
        self.estado = Estado.CONFIRMADA

    def _e_candidata(self, leitura) -> bool:
        """Qualquer caixa acima da confianca minima, salvo uma placa ja lida e reconhecida."""
        return leitura.bbox is not None and not self._ja_lida(leitura)

    def _ja_lida(self, leitura) -> bool:
        return bool(leitura.texto) and leitura.formato_valido and self.registro.deve_ignorar(
            leitura.texto, self.relogio()
        )

    def _quadro_com_placa(self):
        """Quadro novo com placa; conta os quadros sem ela e volta a patrulha ao perder."""
        quadro = self._quadro_novo()
        if quadro is not None and quadro.leitura.bbox is not None:
            self._quadros_sem_placa = 0
            return quadro
        self._quadros_sem_placa += 1
        if self._quadros_sem_placa >= self.parametros.quadros_para_perder:
            self._voltar_a_patrulha(avancar=False)
        return None

    def _iniciar_tentativa(self) -> None:
        self._correcoes = 0
        self._quadros_sem_placa = 0
        self._quadros_lendo = 0
        self._inicio_tentativa = self.relogio()
        self._votacao = self.criar_votacao()
        self._confiancas: list[float] = []

    def _voltar_a_patrulha(self, avancar: bool) -> None:
        """
        Retoma a patrulha do ponto mais proximo da posicao atual. Com `avancar`, pula esse
        ponto (depois de confirmar ou desistir de uma placa, para nao voltar a ela na hora).
        Se a placa apareceu durante a espera entre rondas, volta a esperar o que faltava.
        """
        self.rota.ponto_mais_proximo(self._posicao_atual().base)
        if avancar:
            self.rota.proximo()
        aguardando = self._proxima_ronda_em is not None and self.relogio() < self._proxima_ronda_em
        self.estado = Estado.AGUARDANDO if aguardando else Estado.PATRULHA
        self._iniciar_tentativa()

    def _posicao_atual(self) -> PontoPatrulha:
        status = self.cliente_ptz.status()
        return PontoPatrulha(status["base"]["atual"], status["topo"]["atual"])

    def _mover(self, correcao: Correcao) -> None:
        """
        Manda a correcao e espera o Pi chegar ao alvo. O controle PLANEJA dentro dos limites
        do eixo (o ClientePTZ recusaria um alvo alem deles): se a placa esta alem do limite,
        centraliza ate onde pode; um eixo ja no limite simplesmente nao se move.
        """
        alvos = self.cliente_ptz.status()
        for eixo, delta in (("base", correcao.delta_base), ("topo", correcao.delta_topo)):
            if not delta:
                continue
            atual = alvos[eixo]["alvo"]
            alvo = self.cliente_ptz.limitar(eixo, atual + delta)
            if alvo != atual:
                self.cliente_ptz.mover(eixo, alvo)
        self._aguardar_servo()

    def _ir_para(self, ponto: PontoPatrulha) -> None:
        """Movimento absoluto (patrulha) e espera o Pi chegar."""
        self.cliente_ptz.mover("base", ponto.base)
        self.cliente_ptz.mover("topo", ponto.topo)
        self._aguardar_servo()

    def _aguardar_servo(self) -> None:
        """
        Espera o loop do Pi chegar ao alvo nos dois eixos. Depois disso, so valem quadros
        posteriores, descartando `quadros_descarte_apos_movimento` (atraso do video).
        """
        limite = self.relogio() + TEMPO_MAXIMO_SERVO_S
        while self.relogio() < limite:
            status = self.cliente_ptz.status()
            if all(status[eixo]["atual"] == status[eixo]["alvo"] for eixo in ("base", "topo")):
                break
            self.dormir(INTERVALO_STATUS_SERVO_S)
        self.posicao_alvo = self._posicao_atual()
        self._marcador_quadro = self.pipeline.numero_atual + self.parametros.quadros_descarte_apos_movimento

    def _quadro_novo(self):
        """Proximo quadro posterior ao ultimo movimento (e ao ultimo quadro ja usado)."""
        quadro = self.pipeline.aguardar_quadro(apos=self._marcador_quadro, timeout=TEMPO_MAXIMO_QUADRO_S)
        if quadro is not None:
            self._marcador_quadro = quadro.numero
        return quadro
