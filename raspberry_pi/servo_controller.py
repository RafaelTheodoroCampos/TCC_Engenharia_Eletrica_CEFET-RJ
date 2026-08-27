from adafruit_servokit import ServoKit
import threading
import time
import logging


logger = logging.getLogger(__name__)

# Configuração dos canais PCA9685
BASE_SERVO = 8
TOPO_SERVO = 15

STEP = 1
UPDATE_TIME = 0.01


kit = ServoKit(channels=16)


# Posição atual
base_pos = 90
topo_pos = 90

# Posição desejada
base_target = 90
topo_target = 90

# Última posição efetivamente escrita no PCA9685
_base_escrita = None
_topo_escrita = None


def controlador():

    global base_pos
    global topo_pos

    global base_target
    global topo_target

    global _base_escrita
    global _topo_escrita

    while True:

        # Controle da base
        if base_pos < base_target:
            base_pos += STEP

        elif base_pos > base_target:
            base_pos -= STEP


        # Controle do topo
        if topo_pos < topo_target:
            topo_pos += STEP

        elif topo_pos > topo_target:
            topo_pos -= STEP


        # Envia para PCA9685 apenas quando a posição muda
        try:
            if base_pos != _base_escrita:
                kit.servo[BASE_SERVO].angle = base_pos
                _base_escrita = base_pos

            if topo_pos != _topo_escrita:
                kit.servo[TOPO_SERVO].angle = topo_pos
                _topo_escrita = topo_pos

        except OSError as e:
            logger.error("Falha ao comunicar com o PCA9685: %s", e)


        time.sleep(UPDATE_TIME)



def mover_base(angulo):

    global base_target

    base_target = max(0, min(180, int(angulo)))



def mover_base_relativo(delta):

    global base_target

    base_target = max(0, min(180, int(base_target + delta)))



def mover_topo(angulo):

    global topo_target

    topo_target = max(0, min(180, int(angulo)))



def mover_topo_relativo(delta):

    global topo_target

    topo_target = max(0, min(180, int(topo_target + delta)))


def get_posicoes():

    return {
        "base": {
            "atual": base_pos,
            "alvo": base_target
        },
        "topo": {
            "atual": topo_pos,
            "alvo": topo_target
        }
    }

# inicia o controlador em segundo plano
threading.Thread(
    target=controlador,
    daemon=True
).start()
