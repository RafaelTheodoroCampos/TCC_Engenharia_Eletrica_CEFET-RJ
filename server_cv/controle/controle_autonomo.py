"""
Controle autonomo do PTZ: maquina de estados que acha, centraliza e le a placa.

    PATRULHA --candidata (confianca >= minima, mesmo abaixo do limiar do OCR)--> CENTRALIZANDO
    PATRULHA --candidata no TRAJETO entre dois pontos (deteccao sempre ativa)--> CENTRALIZANDO
    PATRULHA --fim da ronda (ida e volta pela grade)--> AGUARDANDO
    AGUARDANDO --passou o intervalo entre rondas--> PATRULHA (proxima ronda)
    AGUARDANDO --candidata no quadro (continua observando parado)--> CENTRALIZANDO
    CENTRALIZANDO --placa inteira na area util (ou no limite do eixo, sem estar cortada)--> LENDO
    CENTRALIZANDO --perdeu a placa / excedeu correcoes ou tempo--> PATRULHA
    LENDO --votacao com consenso--> resolucao pela frota --> CONFIRMADA --registra--> PATRULHA
    LENDO --placa saiu da area util--> CENTRALIZANDO
    LENDO --sem consenso / perdeu a placa--> PATRULHA
    Placa ja confirmada ha menos de X minutos: ignorada, a patrulha segue.

Sem zoom optico, centralizar nao melhora a resolucao da placa: a centralizacao so traz a placa
para a area util (inteira, a CONTROLE_MARGEM_LEITURA de cada borda). Uma placa alem do limite de
um eixo nunca chega la; se ela esta inteira e o eixo que falta corrigir ja esta no limite, e lida
assim mesmo.

Varias placas no quadro (carretas lado a lado): a busca escolhe a melhor placa ainda nao lida,
e a centralizacao/leitura segue a MESMA placa de um quadro para o outro (a mais proxima de onde
ela deveria estar depois da correcao), nao a de maior confianca.

Consome o PipelinePlacas (nao roda outro detector) e move pelo ClientePTZ. Roda numa
thread propria; so age quando o ArbitroModo diz AUTOMATICO. Cada passo e "olha e move":
mede num quadro novo, manda uma correcao, espera o servo chegar e um quadro posterior.

Cada chamada de executar_passo() faz uma acao curta (um movimento ou uma observacao),
para um comando do D-pad ser atendido logo. Relogio e espera sao injetaveis: os testes
rodam com o simulador em tempo virtual (tests/simulador_ptz.py).
"""
import logging
import math
import threading
import time
from dataclasses import dataclass

from .controlador_p import ControladorProporcional
from .geometria import dentro_da_area_util, erro_em_pixels
from ..visualizacao import recorte_ampliado_jpeg
from .leituras import RegistroLeituras, RegistroPlaca
from .modo import ArbitroModo
from .parametros import ParametrosControle
from .patrulha import RotaPatrulha
from .tipos import Correcao, Estado, LeituraConfirmada, Modo, PontoPatrulha
from .votacao import ResultadoVotacao, VotacaoPlaca
from ..placas.resolucao import ResolvedorPlaca

logger = logging.getLogger(__name__)

INTERVALO_OCIOSO_S = 0.2          # espera entre verificacoes em modo manual
INTERVALO_STATUS_SERVO_S = 0.05   # consulta ao Pi enquanto o servo anda
INTERVALO_PASSO_PATRULHA_S = 0.1  # deslocamento da patrulha em passos pequenos (velocidade limitada)
TEMPO_MAXIMO_SERVO_S = 4.0        # 180 graus a 100 graus/s = 1,8 s; folga para a rede
TEMPO_MAXIMO_QUADRO_S = 2.0       # sem quadro novo nesse tempo = problema no video
ESPERA_APOS_ERRO_S = 1.0          # Pi ou video fora do ar: tenta de novo depois
LEITURAS_POR_VOTO = 3             # ate 3x mais quadros que votos antes de desistir de ler
MINIMO_QUADROS_POR_PONTO = 2      # quadros novos observados em cada ponto da patrulha
MARGEM_MINIMA_NO_LIMITE = 0.01    # eixo no limite: basta a placa nao encostar na borda (nao cortada)
RAIO_RASTREIO = 0.2               # placa seguida: a mais proxima da posicao prevista, ate 20% da largura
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
        resolvedor: ResolvedorPlaca | None = None,   # leitura x frota de placas recorrentes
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
        self.resolvedor = resolvedor or ResolvedorPlaca(registro.frota, parametros.frota_confianca_caractere_max)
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
        self._esperando_campo_livre = False   # acabou de sair de uma placa que ainda esta a vista
        self._quadros_campo_livre = 0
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
            # Acabou de entrar (ou voltar) ao automatico: comeca uma ronda nova, do primeiro ponto.
            self._estava_em_automatico = True
            self._proxima_ronda_em = None
            self.rota.reiniciar()
            self._esperando_campo_livre = False
            self.estado = Estado.PATRULHA
            self._iniciar_tentativa()

        {
            Estado.PATRULHA: self._passo_patrulha,
            Estado.AGUARDANDO: self._passo_aguardando,
            Estado.CENTRALIZANDO: self._passo_centralizando,
            Estado.LENDO: self._passo_lendo,
            Estado.CONFIRMADA: self._voltar_a_patrulha,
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
        Vai devagar ao proximo ponto da ronda, observando o trajeto, e para o tempo de parada
        observando quadros novos. No fim da ronda (ida e volta), fica AGUARDANDO o intervalo.
        """
        if self.rota.ronda_concluida:   # a ultima parada foi interrompida por uma placa
            self._encerrar_ronda()
            return
        if self._ir_para_patrulhando(self.rota.proximo()):
            self.rota.repetir_ultimo()   # placa no trajeto: o ponto alvo ainda nao foi visitado
            return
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
            if self._candidata(quadro) is not None:
                self._iniciar_tentativa()
                self.estado = Estado.CENTRALIZANDO
                return

        if self.rota.ronda_concluida:
            self._encerrar_ronda()

    def _encerrar_ronda(self) -> None:
        self.rota.reiniciar()
        self._proxima_ronda_em = self.relogio() + self.parametros.patrulha_intervalo_s
        self.estado = Estado.AGUARDANDO

    def _passo_aguardando(self) -> None:
        """Parado entre rondas: observa um quadro; no fim do intervalo, comeca a proxima ronda."""
        if self.relogio() >= self._proxima_ronda_em:
            self._proxima_ronda_em = None
            self.estado = Estado.PATRULHA
            return
        self._observar_candidata()

    def _observar_candidata(self) -> bool:
        """Olha um quadro novo; se houver placa candidata, passa a CENTRALIZANDO."""
        quadro = self._quadro_novo()
        if quadro is not None and self._candidata(quadro) is not None:
            self._iniciar_tentativa()
            self.estado = Estado.CENTRALIZANDO
            return True
        return False

    def _passo_centralizando(self) -> None:
        """Uma correcao proporcional por quadro novo, ate a placa ficar pronta para ler, perda ou limite."""
        quadro, placa = self._quadro_com_alvo()
        if quadro is None:
            return
        if self._ja_lida(placa):
            self._voltar_a_patrulha()
            return
        if self._pronta_para_ler(quadro, placa):
            self.estado = Estado.LENDO
            self._votacao = self.criar_votacao()
            self._confiancas = []
            self._melhor_score, self._melhor_recorte = -1.0, None
            self._quadros_lendo = 0
            return

        erro = erro_em_pixels(placa.bbox, quadro.largura, quadro.altura)
        correcao = self.controlador.calcular(erro, quadro.largura, quadro.altura)

        tempo_esgotado = self.relogio() - self._inicio_tentativa > self.parametros.tempo_maximo_centralizar_s
        if self._correcoes >= self.parametros.max_correcoes or tempo_esgotado:
            self._voltar_a_patrulha()
            return
        movidos = self._mover(correcao)
        self._correcoes += 1
        # Onde a placa deve aparecer depois da correcao: a camera girou, a imagem andou ao contrario.
        x, y = self._alvo_px
        self._alvo_px = (x - movidos.get("base", 0.0) / self.parametros.graus_por_pixel_base,
                         y - movidos.get("topo", 0.0) / self.parametros.graus_por_pixel_topo)

    def _passo_lendo(self) -> None:
        """Junta leituras validas na votacao; com consenso, confirma (ou ignora se ja lida)."""
        quadro, leitura = self._quadro_com_alvo()
        if quadro is None:
            return

        # A placa saiu da area util (carreta ainda se mexendo): volta a centralizar.
        if not self._pronta_para_ler(quadro, leitura):
            self.estado = Estado.CENTRALIZANDO
            return

        self._quadros_lendo += 1
        if leitura.placa_detectada and leitura.texto and leitura.formato_valido:
            self._votacao.adicionar(leitura.texto, leitura.confiancas)
            self._confiancas.append(leitura.bbox.score)
            if leitura.recorte is not None and leitura.bbox.score >= self._melhor_score:
                # Zoom digital do historico: o recorte mais confiavel da votacao.
                self._melhor_score, self._melhor_recorte = leitura.bbox.score, leitura.recorte

        if self._votacao.completa:
            resultado = self._votacao.detalhes()
            if resultado is not None:
                self._confirmar(resultado)
            else:
                self._voltar_a_patrulha()
        elif self._quadros_lendo >= LEITURAS_POR_VOTO * self._votacao.total_leituras:
            self._voltar_a_patrulha()   # leituras validas insuficientes

    # --- Auxiliares ---

    def _confirmar(self, votacao: ResultadoVotacao) -> None:
        """
        Resolve a placa votada contra a frota (pode corrigir um caractere lido com duvida, ver
        placas/resolucao.py) e registra a placa resolvida, salvo se ela ja foi lida ha pouco.
        """
        agora = self.relogio()
        resolucao = self.resolvedor.resolver(votacao.placa, votacao.confiancas)
        placa = resolucao.placa
        if self.registro.deve_ignorar(placa, agora):
            self._voltar_a_patrulha()
            return
        self.ultima_confirmada = LeituraConfirmada(
            placa=placa,
            horario=agora,
            votos=votacao.votos,
            total_leituras=len(self._votacao.leituras),
            posicao=self.posicao_alvo,
            leituras=tuple(self._votacao.leituras),
            confianca=sum(self._confiancas) / len(self._confiancas) if self._confiancas else None,
            imagem_jpeg=recorte_ampliado_jpeg(self._melhor_recorte),
            texto_lido=resolucao.texto_lido,
            situacao=resolucao.situacao.value,
            candidatos=resolucao.candidatos,
            certeza_ocr=min(votacao.confiancas) if votacao.confiancas else None,
        )
        self.registro.registrar(self.ultima_confirmada)
        logger.info("Placa confirmada: %s (lida %s, %s, %d/%d)", placa, resolucao.texto_lido,
                    resolucao.situacao.value, votacao.votos, len(self._votacao.leituras))
        self.estado = Estado.CONFIRMADA

    def _pronta_para_ler(self, quadro, placa) -> bool:
        """
        Placa inteira na area util; ou centralizada (zona morta); ou, perto da borda mas sem
        encostar nela (nao cortada), quando a correcao que falta nao move nenhum eixo por
        estarem no limite: a placa esta alem do alcance do PTZ e nao vai chegar mais perto.
        """
        caixa = placa.bbox
        if dentro_da_area_util(caixa, quadro.largura, quadro.altura, self.parametros.margem_leitura):
            return True
        if not dentro_da_area_util(caixa, quadro.largura, quadro.altura, MARGEM_MINIMA_NO_LIMITE):
            return False
        correcao = self.controlador.calcular(erro_em_pixels(caixa, quadro.largura, quadro.altura),
                                             quadro.largura, quadro.altura)
        return correcao is None or not self._alvos_da_correcao(correcao)

    @staticmethod
    def _placas(leitura) -> tuple:
        """Todas as placas do quadro, a melhor primeiro."""
        return leitura.placas or ((leitura,) if leitura.bbox is not None else ())

    def _candidata(self, quadro):
        """
        A placa que a busca deve perseguir neste quadro (None se nenhuma). Atualiza a espera
        pelo campo livre: um quadro vazio so nao basta (o detector pisca na placa cortada),
        exige `quadros_para_perder` quadros seguidos sem nenhuma placa.
        """
        placas = self._placas(quadro.leitura)
        if placas:
            self._quadros_campo_livre = 0
        else:
            self._quadros_campo_livre += 1
            if self._quadros_campo_livre >= self.parametros.quadros_para_perder:
                self._esperando_campo_livre = False
        candidatas = self._filtrar_candidatas(placas)
        return candidatas[0] if candidatas else None

    def _filtrar_candidatas(self, placas) -> list:
        """
        Placas que valem perseguir, a melhor primeiro: qualquer uma acima da confianca minima,
        salvo uma ja lida e reconhecida. Logo depois de sair de uma placa (ate o campo ficar
        livre), so uma placa LEGIVEL e nova: no trajeto lento, a placa que acabou de ser lida
        passa cortada pela borda (sem texto, nao da para saber que ja foi lida) e puxaria o
        controle de volta sem fim; mas uma placa nova ao lado, inteira, e lida e reconhecida.
        """
        candidatas = [p for p in placas if not self._ja_lida(p)]
        if self._esperando_campo_livre:
            candidatas = [p for p in candidatas if p.texto and p.formato_valido]
        return candidatas

    def _seguir_alvo(self, quadro):
        """
        A placa seguida neste quadro. No primeiro quadro da tentativa, a melhor candidata (se so
        houver placas ja lidas, uma delas, para quem chama desistir). Depois, a mais proxima da
        posicao prevista, ate RAIO_RASTREIO da largura: outra placa no quadro nao rouba o alvo.
        """
        placas = self._placas(quadro.leitura)
        if not placas:
            return None
        if self._alvo_px is None:
            candidatas = self._filtrar_candidatas(placas)
            if candidatas:
                escolhida = candidatas[0]
            elif all(self._ja_lida(p) for p in placas):
                escolhida = placas[0]
            else:
                return None
        else:
            x, y = self._alvo_px

            def distancia(placa):
                cx, cy = _centro(placa.bbox)
                return math.hypot(cx - x, cy - y)

            escolhida = min(placas, key=distancia)
            if distancia(escolhida) > RAIO_RASTREIO * quadro.largura:
                return None
        self._alvo_px = _centro(escolhida.bbox)
        return escolhida

    def _ja_lida(self, leitura) -> bool:
        """Placa lida e reconhecida como uma ja registrada ha pouco (inclusive pela correcao da frota)."""
        if not (leitura.texto and leitura.formato_valido):
            return False
        placa = self.resolvedor.resolver(leitura.texto, leitura.confiancas).placa
        agora = self.relogio()
        return self.registro.deve_ignorar(placa, agora) or self.registro.deve_ignorar(leitura.texto, agora)

    def _quadro_com_alvo(self):
        """(quadro novo, placa seguida); conta os quadros sem ela e volta a patrulha ao perder."""
        quadro = self._quadro_novo()
        placa = self._seguir_alvo(quadro) if quadro is not None else None
        if placa is not None:
            self._quadros_sem_placa = 0
            return quadro, placa
        self._quadros_sem_placa += 1
        if self._quadros_sem_placa >= self.parametros.quadros_para_perder:
            self._voltar_a_patrulha()
        return None, None

    def _iniciar_tentativa(self) -> None:
        self._correcoes = 0
        self._quadros_sem_placa = 0
        self._quadros_lendo = 0
        self._inicio_tentativa = self.relogio()
        self._votacao = self.criar_votacao()
        self._confiancas: list[float] = []
        self._melhor_score, self._melhor_recorte = -1.0, None
        self._alvo_px: tuple[float, float] | None = None   # onde a placa seguida deve aparecer

    def _voltar_a_patrulha(self) -> None:
        """
        Depois de ler (ou desistir de) uma placa, a ronda continua de onde parou. Se a placa
        apareceu durante a espera entre rondas, volta a esperar o que faltava.
        """
        aguardando = self._proxima_ronda_em is not None and self.relogio() < self._proxima_ronda_em
        self.estado = Estado.AGUARDANDO if aguardando else Estado.PATRULHA
        self._esperando_campo_livre, self._quadros_campo_livre = True, 0
        self._iniciar_tentativa()

    def _posicao_atual(self) -> PontoPatrulha:
        status = self.cliente_ptz.status()
        return PontoPatrulha(status["base"]["atual"], status["topo"]["atual"])

    def _mover(self, correcao: Correcao) -> dict[str, float]:
        """
        Manda a correcao e espera o Pi chegar ao alvo. O controle PLANEJA dentro dos limites
        do eixo (o ClientePTZ recusaria um alvo alem deles): se a placa esta alem do limite,
        centraliza ate onde pode; um eixo ja no limite simplesmente nao se move. Devolve quanto
        cada eixo realmente girou (graus).
        """
        status, movidos = self.cliente_ptz.status(), {}
        for eixo, alvo in self._alvos_da_correcao(correcao).items():
            self.cliente_ptz.mover(eixo, alvo)
            movidos[eixo] = alvo - status[eixo]["alvo"]
        self._aguardar_servo()
        return movidos

    def _alvos_da_correcao(self, correcao: Correcao) -> dict[str, float]:
        """Alvo de cada eixo que a correcao realmente move, ja dentro dos limites (vazio: nenhum)."""
        status, alvos = self.cliente_ptz.status(), {}
        for eixo, delta in (("base", correcao.delta_base), ("topo", correcao.delta_topo)):
            if not delta:
                continue
            atual = status[eixo]["alvo"]
            alvo = self.cliente_ptz.limitar(eixo, atual + delta)
            if alvo != atual:
                alvos[eixo] = alvo
        return alvos

    def _ir_para_patrulhando(self, ponto: PontoPatrulha) -> bool:
        """
        Vai ao ponto em passos pequenos (PATRULHA_VELOCIDADE_GRAUS_S), os dois eixos juntos, com a
        deteccao ativa: cada passo espera ate INTERVALO_PASSO_PATRULHA_S por um quadro novo. Se
        aparecer uma placa candidata no trajeto, para ali e passa a CENTRALIZANDO (devolve True).
        Os pontos intermediarios ficam entre a origem e o ponto, ambos dentro dos limites.
        """
        origem = self._posicao_atual()
        distancia = max(abs(ponto.base - origem.base), abs(ponto.topo - origem.topo))
        passos = max(1, math.ceil(distancia / (self.parametros.patrulha_velocidade_graus_s * INTERVALO_PASSO_PATRULHA_S)))
        ultimo_quadro_visto = self.pipeline.numero_atual
        enviado = origem
        for i in range(1, passos + 1):
            if self.arbitro.modo_efetivo(self.relogio()) is Modo.MANUAL:
                return False
            inicio_passo = self.relogio()
            alvo = PontoPatrulha(
                round(origem.base + (ponto.base - origem.base) * i / passos, 1),
                round(origem.topo + (ponto.topo - origem.topo) * i / passos, 1),
            )
            if alvo.base != enviado.base:
                self.cliente_ptz.mover("base", alvo.base)
            if alvo.topo != enviado.topo:
                self.cliente_ptz.mover("topo", alvo.topo)
            enviado = alvo

            quadro = self.pipeline.aguardar_quadro(apos=ultimo_quadro_visto, timeout=INTERVALO_PASSO_PATRULHA_S)
            if quadro is not None:
                ultimo_quadro_visto = quadro.numero
                if self._candidata(quadro) is not None:
                    self._aguardar_servo()   # para onde esta e mede a partir dai
                    self._iniciar_tentativa()
                    self.estado = Estado.CENTRALIZANDO
                    return True
            restante = INTERVALO_PASSO_PATRULHA_S - (self.relogio() - inicio_passo)
            if restante > 0:
                self.dormir(restante)   # quadro chegou antes: mantem a velocidade
        self._aguardar_servo()
        return False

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


def _centro(caixa) -> tuple[float, float]:
    return (caixa.x1 + caixa.x2) / 2, (caixa.y1 + caixa.y2) / 2
