import os

from dotenv import load_dotenv

load_dotenv()

PI_HOST = os.getenv("PI_HOST", "192.168.1.240")
PI_PORT = int(os.getenv("PI_PORT", "5000"))
PI_BASE_URL = f"http://{PI_HOST}:{PI_PORT}"

# Caixas com confianca a partir daqui aparecem no video.
CONFIANCA_MINIMA_DETECCAO = float(os.getenv("CONFIANCA_MINIMA_DETECCAO", "0.4"))
# So caixas a partir daqui contam como placa detectada e vao para o OCR (evita
# ler texto de falsos positivos). Valor provisorio, a calibrar na validacao.
LIMIAR_CONFIANCA_OCR = float(os.getenv("LIMIAR_CONFIANCA_OCR", "0.5"))

PORTA_PAINEL = int(os.getenv("PORTA_PAINEL", "5001"))
