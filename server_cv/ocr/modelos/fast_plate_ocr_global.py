import cv2
from fast_plate_ocr import LicensePlateRecognizer

from ..leitor_placa import LeitorPlaca

# Modelos pre-treinados do fast-plate-ocr (github.com/ankandrew/fast-plate-ocr),
# treinados com placas de 65+ paises, incluindo o Brasil.
MODELO_PADRAO = "cct-xs-v2-global-model"


class LeitorPlacaFastPlateOCR(LeitorPlaca):

    def __init__(self, nome_modelo=MODELO_PADRAO):
        self.modelo = LicensePlateRecognizer(nome_modelo, device="cpu")
        # O OpenCV entrega BGR; cada modelo espera RGB ou tons de cinza.
        self._conversao_cor = (
            cv2.COLOR_BGR2GRAY if self.modelo.config.image_color_mode == "grayscale" else cv2.COLOR_BGR2RGB
        )

    def ler(self, imagem_recortada) -> str | None:
        return self.ler_varias([imagem_recortada])[0]

    def ler_com_confianca(self, imagem_recortada) -> tuple[str | None, tuple[float, ...] | None]:
        imagem = cv2.cvtColor(imagem_recortada, self._conversao_cor)
        predicao = self.modelo.run([imagem], return_confidence=True)[0]
        if not predicao.plate:
            return None, None
        # char_probs cobre todas as posições do modelo (10); as do fim são preenchimento.
        return predicao.plate, tuple(float(p) for p in predicao.char_probs[:len(predicao.plate)])

    def ler_varias(self, imagens_recortadas) -> list[str | None]:
        imagens = [cv2.cvtColor(imagem, self._conversao_cor) for imagem in imagens_recortadas]
        predicoes = self.modelo.run(imagens)
        return [predicao.plate or None for predicao in predicoes]
