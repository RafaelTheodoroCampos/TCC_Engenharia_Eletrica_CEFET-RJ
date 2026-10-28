import os
from pathlib import Path

from dotenv import load_dotenv

# Caminho explicito: sem ele o python-dotenv procura o .env a partir da pasta de onde
# o programa foi chamado (a raiz do repositorio) e nunca acha o server_cv/.env.
load_dotenv(Path(__file__).resolve().parent / ".env")

PI_HOST = os.getenv("PI_HOST", "192.168.1.240")
PI_PORT = int(os.getenv("PI_PORT", "5000"))
PI_BASE_URL = f"http://{PI_HOST}:{PI_PORT}"

# Caixas com confianca a partir daqui aparecem no video.
CONFIANCA_MINIMA_DETECCAO = float(os.getenv("CONFIANCA_MINIMA_DETECCAO", "0.4"))
# So caixas a partir daqui contam como placa detectada e vao para o OCR (evita
# ler texto de falsos positivos). Valor provisorio, a calibrar na validacao.
LIMIAR_CONFIANCA_OCR = float(os.getenv("LIMIAR_CONFIANCA_OCR", "0.5"))

PORTA_PAINEL = int(os.getenv("PORTA_PAINEL", "5001"))

# --- Controle autonomo do PTZ (server_cv/controle/) ---
# Valores iniciais; graus por pixel e tempos devem ser medidos na bancada
# (avaliacao/medir_calibracao.py) antes da sintonia.
CONTROLE_KP = float(os.getenv("CONTROLE_KP", "0.7"))
CONTROLE_ZONA_MORTA = float(os.getenv("CONTROLE_ZONA_MORTA", "0.05"))          # fracao do quadro
CONTROLE_PASSO_MAXIMO_GRAUS = float(os.getenv("CONTROLE_PASSO_MAXIMO_GRAUS", "10"))
# Graus por pixel COM SINAL (convencao do D-pad: placa a direita pede base +, abaixo pede
# topo +). Negativo se a calibracao mostrar o eixo invertido (a imagem do Pi e espelhada).
GRAUS_POR_PIXEL_BASE = float(os.getenv("GRAUS_POR_PIXEL_BASE", "0.043"))
GRAUS_POR_PIXEL_TOPO = float(os.getenv("GRAUS_POR_PIXEL_TOPO", "0.043"))
CONTROLE_MAX_CORRECOES = int(os.getenv("CONTROLE_MAX_CORRECOES", "8"))
CONTROLE_TEMPO_MAXIMO_CENTRALIZAR_S = float(os.getenv("CONTROLE_TEMPO_MAXIMO_CENTRALIZAR_S", "10"))
CONTROLE_QUADROS_PARA_PERDER = int(os.getenv("CONTROLE_QUADROS_PARA_PERDER", "3"))
CONTROLE_QUADROS_DESCARTE_APOS_MOVIMENTO = int(os.getenv("CONTROLE_QUADROS_DESCARTE_APOS_MOVIMENTO", "1"))

# Limites de cada eixo (graus comandados), da montagem real. Regra geral: todo movimento do
# servidor (patrulha, centralizacao e D-pad) passa pelo ClientePTZ, que RECUSA qualquer comando
# cujo alvo passaria do limite (a camera nao se move). Topo provisorio: confirmar na montagem.
PTZ_BASE_MIN = float(os.getenv("PTZ_BASE_MIN", "30"))
PTZ_BASE_MAX = float(os.getenv("PTZ_BASE_MAX", "150"))
PTZ_TOPO_MIN = float(os.getenv("PTZ_TOPO_MIN", "60"))
PTZ_TOPO_MAX = float(os.getenv("PTZ_TOPO_MAX", "130"))

# A faixa da patrulha e cortada para dentro dos limites do PTZ.
PATRULHA_BASE_MIN = float(os.getenv("PATRULHA_BASE_MIN", "30"))
PATRULHA_BASE_MAX = float(os.getenv("PATRULHA_BASE_MAX", "150"))
# Passo da varredura: ~70% do campo de visao horizontal MEDIDO (graus/pixel x 1280),
# senao uma placa pode cair entre dois pontos e nunca aparecer (ponto cego).
PATRULHA_PASSO_GRAUS = float(os.getenv("PATRULHA_PASSO_GRAUS", "35"))
PATRULHA_TOPO = float(os.getenv("PATRULHA_TOPO", "90"))
PATRULHA_TEMPO_PARADA_S = float(os.getenv("PATRULHA_TEMPO_PARADA_S", "1.0"))
# Depois de cada ronda (varredura de ponta a ponta), espera esse tempo parado antes da proxima.
PATRULHA_INTERVALO_S = float(os.getenv("PATRULHA_INTERVALO_S", "120"))
# Lista manual de pontos "base:topo;base:topo;..." (ex.: baias da planta). Vazia = varredura gerada.
PATRULHA_PONTOS = os.getenv("PATRULHA_PONTOS", "")

VOTACAO_LEITURAS = int(os.getenv("VOTACAO_LEITURAS", "5"))
VOTACAO_MINIMO_CONCORDANCIA = int(os.getenv("VOTACAO_MINIMO_CONCORDANCIA", "3"))
TEMPO_IGNORAR_PLACA_MIN = float(os.getenv("TEMPO_IGNORAR_PLACA_MIN", "5"))       # alteravel pelo operador
TEMPO_RETORNO_AUTOMATICO_S = float(os.getenv("TEMPO_RETORNO_AUTOMATICO_S", "120"))
