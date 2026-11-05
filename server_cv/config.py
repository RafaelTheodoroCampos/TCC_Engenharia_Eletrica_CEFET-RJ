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
# Placa inteira e pelo menos a essa fracao do quadro de cada borda ja pode ser lida: sem zoom
# optico, centralizar nao melhora a resolucao, so garante a placa inteira no quadro.
CONTROLE_MARGEM_LEITURA = float(os.getenv("CONTROLE_MARGEM_LEITURA", "0.05"))
CONTROLE_PASSO_MAXIMO_GRAUS = float(os.getenv("CONTROLE_PASSO_MAXIMO_GRAUS", "10"))
# Graus por pixel COM SINAL (convencao do D-pad: placa a direita pede base +, abaixo pede
# topo +). Negativo se a calibracao mostrar o eixo invertido (a imagem do Pi e espelhada).
GRAUS_POR_PIXEL_BASE = float(os.getenv("GRAUS_POR_PIXEL_BASE", "0.043"))
GRAUS_POR_PIXEL_TOPO = float(os.getenv("GRAUS_POR_PIXEL_TOPO", "0.043"))
CONTROLE_MAX_CORRECOES = int(os.getenv("CONTROLE_MAX_CORRECOES", "8"))
# Placa achada na borda durante o trajeto pede 3 a 4 correcoes; a ~1,4 FPS cada uma leva ~3,5 s.
CONTROLE_TEMPO_MAXIMO_CENTRALIZAR_S = float(os.getenv("CONTROLE_TEMPO_MAXIMO_CENTRALIZAR_S", "20"))
CONTROLE_QUADROS_PARA_PERDER = int(os.getenv("CONTROLE_QUADROS_PARA_PERDER", "3"))
CONTROLE_QUADROS_DESCARTE_APOS_MOVIMENTO = int(os.getenv("CONTROLE_QUADROS_DESCARTE_APOS_MOVIMENTO", "1"))

# Limites de cada eixo (graus comandados), da montagem real. Regra geral: todo movimento do
# servidor (patrulha, centralizacao e D-pad) passa pelo ClientePTZ, que RECUSA qualquer comando
# cujo alvo passaria do limite (a camera nao se move). Topo provisorio: confirmar na montagem.
PTZ_BASE_MIN = float(os.getenv("PTZ_BASE_MIN", "30"))
PTZ_BASE_MAX = float(os.getenv("PTZ_BASE_MAX", "150"))
PTZ_TOPO_MIN = float(os.getenv("PTZ_TOPO_MIN", "60"))
PTZ_TOPO_MAX = float(os.getenv("PTZ_TOPO_MAX", "130"))

# Patrulha: grade (base x topo) em serpentina, com ida e volta (cada ponto visitado duas
# vezes por ronda). A faixa da patrulha e cortada para dentro dos limites do PTZ.
PATRULHA_BASE_MIN = float(os.getenv("PATRULHA_BASE_MIN", "30"))
PATRULHA_BASE_MAX = float(os.getenv("PATRULHA_BASE_MAX", "150"))
PATRULHA_TOPO_MIN = float(os.getenv("PATRULHA_TOPO_MIN", "75"))
PATRULHA_TOPO_MAX = float(os.getenv("PATRULHA_TOPO_MAX", "120"))
# Passos da grade: ~70% do campo de visao MEDIDO (horizontal = |graus/pixel base| x 1280,
# vertical = |graus/pixel topo| x 960), senao uma placa pode cair num ponto cego.
PATRULHA_PASSO_GRAUS = float(os.getenv("PATRULHA_PASSO_GRAUS", "35"))
PATRULHA_PASSO_TOPO_GRAUS = float(os.getenv("PATRULHA_PASSO_TOPO_GRAUS", "25"))
# Velocidade dos deslocamentos da patrulha (a deteccao segue ativa durante o trajeto).
PATRULHA_VELOCIDADE_GRAUS_S = float(os.getenv("PATRULHA_VELOCIDADE_GRAUS_S", "20"))
PATRULHA_TEMPO_PARADA_S = float(os.getenv("PATRULHA_TEMPO_PARADA_S", "3.0"))
# Depois de cada ronda (ida e volta completas), espera esse tempo parado antes da proxima.
PATRULHA_INTERVALO_S = float(os.getenv("PATRULHA_INTERVALO_S", "120"))
# Lista manual de pontos "base:topo;base:topo;..." (ex.: baias da planta). Vazia = grade gerada.
PATRULHA_PONTOS = os.getenv("PATRULHA_PONTOS", "")

VOTACAO_LEITURAS = int(os.getenv("VOTACAO_LEITURAS", "5"))
VOTACAO_MINIMO_CONCORDANCIA = int(os.getenv("VOTACAO_MINIMO_CONCORDANCIA", "3"))
TEMPO_IGNORAR_PLACA_MIN = float(os.getenv("TEMPO_IGNORAR_PLACA_MIN", "5"))       # alteravel pelo operador
TEMPO_RETORNO_AUTOMATICO_S = float(os.getenv("TEMPO_RETORNO_AUTOMATICO_S", "120"))

# --- Histórico e frota de placas recorrentes (SQLite, fora do Git) ---
BANCO_DADOS_CAMINHO = os.getenv("BANCO_DADOS_CAMINHO", str(Path(__file__).resolve().parent / "dados" / "harpilogix.db"))
# Correção automática pela frota: um caractere conta como lido com dúvida abaixo desta certeza do
# OCR. Valor calibrado nas placas de teste do RodoSol (avaliacao/calibrar_confianca_caractere.py).
FROTA_CONFIANCA_CARACTERE_MAX = float(os.getenv("FROTA_CONFIANCA_CARACTERE_MAX", "0.9"))

# --- Integração com o supervisório (Elipse E3) via servidor OPC UA (server_cv/integracao/) ---
# Desligado por padrão: sem certificado e senha configurados, o servidor não deve subir.
OPCUA_HABILITADO = os.getenv("OPCUA_HABILITADO", "false").lower() == "true"
OPCUA_ENDPOINT = os.getenv("OPCUA_ENDPOINT", "opc.tcp://0.0.0.0:4840/harpilogix")
OPCUA_USUARIO = os.getenv("OPCUA_USUARIO", "")
OPCUA_SENHA = os.getenv("OPCUA_SENHA", "")
_PASTA_PKI = Path(__file__).resolve().parent / "dados" / "pki"   # fora do Git, como o banco
OPCUA_CERTIFICADO = os.getenv("OPCUA_CERTIFICADO", str(_PASTA_PKI / "harpilogix_cert.der"))
OPCUA_CHAVE = os.getenv("OPCUA_CHAVE", str(_PASTA_PKI / "harpilogix_chave.pem"))
# Sem quadro novo por mais que isso: VideoOk = false, Estado = ERRO e o heartbeat para.
OPCUA_IDADE_MAXIMA_QUADRO_S = float(os.getenv("OPCUA_IDADE_MAXIMA_QUADRO_S", "5"))
