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


def _ipv4_do_nome(host):
    """IP de um nome (ex.: Rafael.local, via mDNS); o proprio host se ja for IP; None se nao resolver."""
    try:
        return socket.getaddrinfo(host, None, socket.AF_INET)[0][4][0]
    except (socket.gaierror, IndexError):
        return None


def resolver_host_do_pi(host_configurado, porta):
    """
    Devolve sempre um IP. PI_HOST pode ser o nome do Pi (Rafael.local), que vale em qualquer
    rede: ele e resolvido UMA vez aqui. No Windows, cada requisicao pelo nome .local custa ~2 s
    (outras resolucoes sao tentadas antes do mDNS), contra ~0,03 s pelo IP.
    """
    ip = _ipv4_do_nome(host_configurado)
    if ip and _responde_como_pi(ip, porta):
        if ip != host_configurado:
            print(f"Pi {host_configurado} encontrado em {ip}")
        return ip

    print(f"Pi nao respondeu em {host_configurado}:{porta}, escaneando a rede local...")
    host_encontrado = escanear_rede(porta)
    if host_encontrado:
        print(f"Pi encontrado em {host_encontrado}")
        return host_encontrado

    raise ConnectionError(
        "Pi nao encontrado nem no IP configurado nem na varredura da rede local"
    )
