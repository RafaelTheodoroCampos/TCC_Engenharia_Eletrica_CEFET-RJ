import logging
import threading
import time

import cv2

logger = logging.getLogger(__name__)

INTERVALO_WATCHDOG = 1      # segundos entre checagens do watchdog
TIMEOUT_SEM_FRAME = 5       # segundos sem frame novo = conexao considerada morta
BACKOFF_INICIAL = 2         # espera antes da primeira tentativa de reconexao
BACKOFF_MAXIMO = 30         # teto do backoff - evita martelar o Pi com tentativas continuas
ESPERA_CONSUMIDOR_S = 1     # frames() reavalia se ainda esta rodando nesse intervalo


class VideoStream:
    """
    Le o stream MJPEG do Pi numa thread propria, sempre mantendo so o frame
    mais recente. Sem isso, um consumidor mais lento que a taxa de chegada dos
    frames (ex: rodando deteccao em CPU) acumula uma fila crescente dentro do
    cv2.VideoCapture e passa a exibir frames cada vez mais atrasados.

    Cada frame recebido ganha um numero, e frames() so entrega frames NOVOS: se o
    Pi parar de mandar, o consumidor espera em vez de receber a mesma imagem de
    novo (o controle do PTZ trataria uma imagem antiga como posterior ao movimento).

    Conexao travada: cap.read() as vezes fica bloqueado para sempre em vez de falhar,
    e cap.release() de outra thread nem sempre o destrava. Por isso cada conexao roda
    numa thread com um numero de geracao: se nao chega frame por TIMEOUT_SEM_FRAME,
    o watchdog abandona a thread travada e abre uma conexao nova numa thread nova.
    A antiga, se um dia retornar, ve que e de uma geracao velha e encerra sozinha.
    A reconexao por falha de leitura usa backoff exponencial (com teto) para nao
    ficar tentando sem parar caso o Pi continue fora do ar.
    """

    def __init__(self, url, criar_captura=cv2.VideoCapture):
        self.url = url
        self._criar_captura = criar_captura
        self._condition = threading.Condition()
        self._frame_atual = None
        self._numero_frame = 0
        self._geracao = 0
        self._rodando = False
        self._ultimo_frame_em = None
        self._thread_watchdog = None

    def abrir(self):
        self._rodando = True
        self._ultimo_frame_em = time.time()
        self._iniciar_captura()
        self._thread_watchdog = threading.Thread(target=self._loop_watchdog, daemon=True)
        self._thread_watchdog.start()

    def fechar(self):
        with self._condition:
            self._rodando = False
            self._geracao += 1          # qualquer thread de captura viva fica obsoleta
            self._condition.notify_all()
        if self._thread_watchdog is not None:
            self._thread_watchdog.join(timeout=2)

    def _iniciar_captura(self):
        with self._condition:
            self._geracao += 1
            geracao = self._geracao
        threading.Thread(target=self._loop_captura, args=(geracao,), daemon=True).start()

    def _ativa(self, geracao):
        return self._rodando and geracao == self._geracao

    def _loop_captura(self, geracao):
        backoff = BACKOFF_INICIAL
        cap = self._criar_captura(self.url)
        try:
            while self._ativa(geracao):
                ok, frame = cap.read()
                if not self._ativa(geracao):
                    break   # thread abandonada pelo watchdog: descarta o que leu

                if ok:
                    backoff = BACKOFF_INICIAL
                    self._ultimo_frame_em = time.time()
                    with self._condition:
                        self._frame_atual = frame
                        self._numero_frame += 1
                        self._condition.notify_all()
                    continue

                logger.warning("VideoStream: falha ao ler %s, reconectando em %ss", self.url, backoff)
                time.sleep(backoff)
                if not self._ativa(geracao):
                    break
                cap.release()
                cap = self._criar_captura(self.url)
                backoff = min(backoff * 2, BACKOFF_MAXIMO)
        finally:
            cap.release()

    def _loop_watchdog(self):
        while self._rodando:
            time.sleep(INTERVALO_WATCHDOG)
            parado_ha = time.time() - self._ultimo_frame_em
            if self._rodando and parado_ha > TIMEOUT_SEM_FRAME:
                logger.warning("VideoStream: sem frame novo ha %.0fs, abrindo conexao nova", parado_ha)
                # Reinicia a contagem para nao disparar de novo antes da conexao nova responder.
                self._ultimo_frame_em = time.time()
                self._iniciar_captura()

    def frames(self):
        """Gera cada frame NOVO (copia), na ordem de chegada; nunca repete um frame."""
        if not self._rodando:
            self.abrir()

        ultimo_entregue = 0
        while self._rodando:
            with self._condition:
                chegou = self._condition.wait_for(
                    lambda: self._numero_frame > ultimo_entregue or not self._rodando, ESPERA_CONSUMIDOR_S
                )
                if not chegou or not self._rodando:
                    continue
                ultimo_entregue = self._numero_frame
                frame = self._frame_atual
            # Copia defensiva: quem consome o frame desenha em cima dele (overlay).
            yield frame.copy()

    def __enter__(self):
        self.abrir()
        return self

    def __exit__(self, *_):
        self.fechar()
