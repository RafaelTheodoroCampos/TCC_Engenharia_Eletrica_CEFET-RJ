import concurrent.futures
import ipaddress
import json
import socket
import urllib.request

TIMEOUT_PROBE = 0.3


def _responde_como_pi(host, porta):
    try:
        url = f"http://{host}:{porta}/status"
        with urllib.request.urlopen(url, timeout=TIMEOUT_PROBE) as resp:
            dados = json.loads(resp.read())
            return "base" in dados and "topo" in dados
    except Exception:
        return False


def _subrede_local():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip_local = s.getsockname()[0]
    finally:
        s.close()
    return ipaddress.ip_network(f"{ip_local}/24", strict=False)


def escanear_rede(porta):
    candidatos = [str(ip) for ip in _subrede_local().hosts()]

    with concurrent.futures.ThreadPoolExecutor(max_workers=50) as executor:
        for host, encontrado in executor.map(
            lambda h: (h, _responde_como_pi(h, porta)), candidatos
        ):
            if encontrado:
                return host
    return None


def resolver_host_do_pi(host_configurado, porta):
    if _responde_como_pi(host_configurado, porta):
        return host_configurado

    print(f"Pi nao respondeu em {host_configurado}:{porta}, escaneando a rede local...")
    host_encontrado = escanear_rede(porta)
    if host_encontrado:
        print(f"Pi encontrado em {host_encontrado}")
        return host_encontrado

    raise ConnectionError(
        "Pi nao encontrado nem no IP configurado nem na varredura da rede local"
    )
