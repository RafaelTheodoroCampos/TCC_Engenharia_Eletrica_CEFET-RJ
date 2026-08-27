# raspberry_pi — código que roda no Raspberry Pi

Esta pasta é o que está de fato implantado no Pi (clonado em `~/Documents/Servo_Control`, rodando
como serviço systemd `servo_api`). Editar aqui é só preparação — a mudança só vale de verdade
depois de `git push` + `git pull` no Pi + reiniciar o serviço.

O Pi é deliberadamente **simples**: só recebe comandos de movimentação do PTZ via API e transmite
o vídeo da câmera — não serve mais nenhuma página web. O painel de operação (vídeo com detecção +
D-pad) roda em [`server_cv/painel_web/`](../server_cv/painel_web/), que fala com essas rotas por
HTTP. Toda a inteligência de visão computacional (detecção de placa, OCR, decisão de controle)
também roda fora daqui, em [`server_cv/`](../server_cv/).

## Arquivos

- `app.py` — rotas Flask (`/base`, `/topo`, `/base/relativo`, `/topo/relativo`, `/status`,
  `/video_feed`) — API pura, sem nenhuma página HTML.
- `servo_controller.py` — thread de controle dos servos via PCA9685/ServoKit.
- `camera_stream.py` — captura da câmera (Picamera2) e geração do stream MJPEG.
- `requirements.txt` — dependências Python específicas do Pi (picamera2/libcamera vêm via apt,
  não pip — ver comentário no próprio arquivo).

## Deploy

```bash
# no Pi, dentro de ~/Documents/Servo_Control
git pull
sudo systemctl restart servo_api
```
