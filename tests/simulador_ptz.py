"""
Camera PTZ virtual para testar o controle autonomo sem o Pi.

Mundo simples: a placa esta num angulo fixo (base_placa, topo_placa). Dada a posicao
atual do PTZ e os graus por pixel "reais" do simulador, calcula onde a placa
apareceria no quadro (caixa em pixels), cortando a caixa na borda quando a placa
esta parcialmente fora (com confianca baixa, abaixo do limiar do OCR), e nada quando
esta totalmente fora. Convencao de sinal igual a do controle: placa num angulo de
base maior aparece a direita (x > 0); num angulo de topo maior, abaixo (y > 0).

Faz o papel dos dois lados que o ControleAutonomo usa:
- ClientePTZ: mover, mover_relativo, status (limites 0 a 180, como o Pi; o servo
  chega ao alvo na hora, o atraso e simulado pelo relogio)
- PipelinePlacas: numero_atual e aguardar_quadro(apos, timeout); os quadros chegam pelo
  relogio virtual, um a cada `segundos_por_quadro` (~5 FPS, como no PC), entao o tempo
  gasto em outras esperas (servo, passos da patrulha) tambem conta
"""
from server_cv.ocr.formato_placa import e_placa_valida
from server_cv.pipeline import QuadroProcessado
from server_cv.reconhecimento import LeituraPlaca
from server_cv.roi.tipos import BoundingBox

CONFIANCA_PLACA_INTEIRA = 0.9
CONFIANCA_PLACA_CORTADA = 0.45   # abaixo do limiar do OCR (0,5): vira candidata, mas sem leitura


class RelogioVirtual:
    """Substitui time.time/time.sleep: o teste roda instantaneamente."""

    def __init__(self, inicio: float = 1_000_000.0):
        self.agora = inicio

    def __call__(self) -> float:
        return self.agora

    def dormir(self, segundos: float) -> None:
        self.agora += segundos


class SimuladorPTZ:

    def __init__(self, base_placa: float, topo_placa: float, graus_por_pixel_real: float,
                 relogio: RelogioVirtual, largura: int = 1280, altura: int = 960,
                 texto_placa: str = "LSN4I49", leituras_ocr: list[str] | None = None,
                 base_inicial: float = 90, topo_inicial: float = 90,
                 largura_placa_px: int = 200, altura_placa_px: int = 60,
                 segundos_por_quadro: float = 0.2):
        self.base_placa, self.topo_placa = base_placa, topo_placa
        self.graus_por_pixel_real = graus_por_pixel_real
        self.relogio = relogio
        self.largura, self.altura = largura, altura
        self.texto_placa = texto_placa
        self.leituras_ocr = list(leituras_ocr or [])   # leituras com erro, em ciclo
        self.base, self.topo = base_inicial, topo_inicial
        self.largura_placa_px, self.altura_placa_px = largura_placa_px, altura_placa_px
        self.segundos_por_quadro = segundos_por_quadro
        self.placa_presente = True
        self.falha_deteccao_a_cada = 0   # >0: o detector "pisca" (perde a placa) a cada N quadros
        self._inicio = relogio()
        self.limites = {"base": (0.0, 180.0), "topo": (0.0, 180.0)}   # o controle planeja dentro disso
        self.movimentos: list[tuple[str, str, float]] = []
        self._indice_ocr = 0

    # --- lado ClientePTZ ---

    def mover(self, eixo, angulo):
        self._definir(eixo, angulo)
        self.movimentos.append(("mover", eixo, angulo))
        return {"ok": True}

    def mover_relativo(self, eixo, delta):
        self._definir(eixo, getattr(self, eixo) + delta)
        self.movimentos.append(("mover_relativo", eixo, delta))
        return {"ok": True}

    def limitar(self, eixo, angulo):
        minimo, maximo = self.limites[eixo]
        return max(minimo, min(maximo, float(angulo)))

    def status(self):
        return {eixo: {"atual": getattr(self, eixo), "alvo": getattr(self, eixo)} for eixo in ("base", "topo")}

    def _definir(self, eixo, angulo):
        setattr(self, eixo, max(0.0, min(180.0, float(angulo))))

    # --- lado PipelinePlacas ---

    @property
    def numero_atual(self) -> int:
        return int((self.relogio() - self._inicio) / self.segundos_por_quadro + 1e-9)

    def aguardar_quadro(self, apos, timeout):
        """
        Como o pipeline real: devolve o quadro mais recente se ele for posterior a `apos`;
        senao espera o proximo, ate `timeout` (None se nao chegar a tempo: pipeline lento).
        """
        if self.numero_atual <= apos:
            espera = self._inicio + (apos + 1) * self.segundos_por_quadro - self.relogio()
            if espera > timeout + 1e-9:
                self.relogio.dormir(timeout)
                return None
            self.relogio.dormir(max(0.0, espera))
        return QuadroProcessado(self.numero_atual, self._leitura(), self.largura, self.altura)

    def centro_da_placa_em_pixels(self) -> tuple[float, float]:
        return (
            self.largura / 2 + (self.base_placa - self.base) / self.graus_por_pixel_real,
            self.altura / 2 + (self.topo_placa - self.topo) / self.graus_por_pixel_real,
        )

    def _leitura(self) -> LeituraPlaca:
        agora = self.relogio()
        if not self.placa_presente:
            return LeituraPlaca(agora, False, None)
        if self.falha_deteccao_a_cada and self.numero_atual % self.falha_deteccao_a_cada == 0:
            return LeituraPlaca(agora, False, None)

        cx, cy = self.centro_da_placa_em_pixels()
        x1, x2 = cx - self.largura_placa_px / 2, cx + self.largura_placa_px / 2
        y1, y2 = cy - self.altura_placa_px / 2, cy + self.altura_placa_px / 2
        visivel = (max(0, x1), max(0, y1), min(self.largura, x2), min(self.altura, y2))
        if visivel[2] <= visivel[0] or visivel[3] <= visivel[1]:
            return LeituraPlaca(agora, False, None)   # totalmente fora do quadro

        inteira = visivel == (x1, y1, x2, y2)
        caixa = BoundingBox(*(int(v) for v in visivel),
                            CONFIANCA_PLACA_INTEIRA if inteira else CONFIANCA_PLACA_CORTADA, "license_plate")
        if not inteira:
            return LeituraPlaca(agora, False, caixa)
        texto = self._proxima_leitura_ocr()
        return LeituraPlaca(agora, True, caixa, texto=texto, formato_valido=e_placa_valida(texto))

    def _proxima_leitura_ocr(self) -> str:
        if not self.leituras_ocr:
            return self.texto_placa
        texto = self.leituras_ocr[self._indice_ocr % len(self.leituras_ocr)]
        self._indice_ocr += 1
        return texto
