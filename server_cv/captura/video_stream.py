import threading
import time

import cv2

INTERVALO_WATCHDOG = 1     # segundos entre checagens do watchdog
TIMEOUT_SEM_FRAME = 5       # segundos sem frame novo = conexao considerada morta
BACKOFF_INICIAL = 2         # espera antes da primeira tentativa de reconexao
BACKOFF_MAXIMO = 30         # teto do backoff - evita martelar o Pi com tentativas continuas


class VideoStream:
    """
    Le o stream MJPEG do Pi numa thread propria, sempre mantendo so o frame
    mais recente. Sem isso, um consumidor mais lento que a taxa de chegada dos
    frames (ex: rodando deteccao em CPU) acumula uma fila crescente dentro do
    cv2.VideoCapture e passa a exibir frames cada vez mais atrasados.

    Uma segunda thread (watchdog) cuida do caso em que a conexao trava de
    verdade (o Pi reiniciou, a rede caiu): cap.read() as vezes fica bloqueado
    para sempre em vez de simplesmente falhar, entao so dá pra destravar
    chamando cap.release() de outra thread. O watchdog detecta a ausencia de
    frames novos e forca isso; a reconexao em si usa backoff exponencial (com
    teto) para nao ficar tentando sem parar caso o Pi continue fora do ar.
    """

    def __init__(self, url):
        self.url = url
        self._cap = None
        self._cap_lock = threading.Lock()
        self._frame_atual = None
        self._condition = threading.Condition()
        self._rodando = False
        self._thread_captura = None
        self._thread_watchdog = None
        self._ultimo_frame_em = None

    def abrir(self):
        self._rodando = True
        self._reconectar()

        self._thread_captura = threading.Thread(target=self._loop_captura, daemon=True)
        self._thread_watchdog = threading.Thread(target=self._loop_watchdog, daemon=True)
        self._thread_captura.start()
        self._thread_watchdog.start()

    def fechar(self):
        self._rodando = False

        with self._cap_lock:
            if self._cap is not None:
                self._cap.release()
                self._cap = None

        if self._thread_captura is not None:
            self._thread_captura.join(timeout=2)
        if self._thread_watchdog is not None:
            self._thread_watchdog.join(timeout=2)

    def _reconectar(self):
        with self._cap_lock:
            if self._cap is not None:
                self._cap.release()
            self._cap = cv2.VideoCapture(self.url)
        self._ultimo_frame_em = time.time()

    def _loop_captura(self):
        backoff = BACKOFF_INICIAL

        while self._rodando:
            with self._cap_lock:
                cap = self._cap
            ok, frame = cap.read() if cap is not None else (False, None)

            if ok:
                backoff = BACKOFF_INICIAL
                self._ultimo_frame_em = time.time()
                with self._condition:
                    self._frame_atual = frame
                    self._condition.notify_all()
                continue

            if not self._rodando:
                break

            print(f"VideoStream: falha ao ler {self.url}, reconectando em {backoff}s...")
            time.sleep(backoff)
            if not self._rodando:
                break
            self._reconectar()
            backoff = min(backoff * 2, BACKOFF_MAXIMO)

    def _loop_watchdog(self):
        while self._rodando:
            time.sleep(INTERVALO_WATCHDOG)

            if self._ultimo_frame_em is None:
                continue

            parado_ha = time.time() - self._ultimo_frame_em
            if parado_ha > TIMEOUT_SEM_FRAME:
                print(f"VideoStream: sem frame novo ha {parado_ha:.0f}s, forcando desbloqueio...")
                with self._cap_lock:
                    if self._cap is not None:
                        self._cap.release()
                # evita o watchdog disparar de novo antes do _loop_captura
                # ter chance de perceber a falha e reconectar (com seu proprio backoff)
                self._ultimo_frame_em = time.time()

    def frames(self):
        if self._cap is None:
            self.abrir()

        while self._rodando:
            with self._condition:
                self._condition.wait(timeout=1)
                frame = self._frame_atual
            # copia defensiva: quem consome o frame costuma desenhar em cima
            # dele (bounding boxes, overlay). Sem copiar, esse desenho mutaria
            # o mesmo array guardado em _frame_atual - e se nenhum frame novo
            # chegar antes do proximo timeout, o consumidor recebe de novo o
            # MESMO array ja anotado e desenha por cima de novo (efeito "eco"
            # visual, anotacoes se acumulando a cada rodada).
            if frame is not None:
                yield frame.copy()

    def __enter__(self):
        self.abrir()
        return self

    def __exit__(self, *_):
        self.fechar()
