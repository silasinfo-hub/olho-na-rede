"""Checagens de disponibilidade: ping (ICMP) e HTTP.

Cada função retorna (online: bool, latency_ms: float | None).
"""
import re
import subprocess
import time
import urllib.error
import urllib.request


def check_ping(address: str, timeout: int = 2) -> tuple[bool, float | None]:
    """Ping usando o comando do sistema (funciona em Linux e Windows)."""
    # -c/-n = quantidade de pacotes; -W/-w = timeout
    import platform

    if platform.system() == "Windows":
        cmd = ["ping", "-n", "1", "-w", str(timeout * 1000), address]
    else:
        cmd = ["ping", "-c", "1", "-W", str(timeout), address]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 2)
    except (subprocess.TimeoutExpired, OSError):
        return False, None
    if result.returncode != 0:
        return False, None
    match = re.search(r"time[=<]([\d.]+)\s*ms", result.stdout)
    latency = float(match.group(1)) if match else None
    return True, latency


def check_http(address: str, timeout: int = 3) -> tuple[bool, float | None]:
    """GET simples; qualquer resposta HTTP (mesmo 404) conta como online."""
    url = address if address.startswith(("http://", "https://")) else f"http://{address}"
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            response.read(1)
    except urllib.error.HTTPError:
        pass  # servidor respondeu (ex.: 404) = está no ar
    except (urllib.error.URLError, OSError):
        return False, None
    latency = (time.perf_counter() - start) * 1000
    return True, round(latency, 1)


def check_host(address: str, check_type: str) -> tuple[bool, float | None]:
    if check_type == "http":
        return check_http(address)
    return check_ping(address)


def collect_temperature(address: str, device_type: str) -> float | None:
    """Temperatura do equipamento em °C — PONTO DE EXTENSÃO (SNMP).

    Roteadores, switches e servidores costumam expor temperatura via SNMP
    (ex.: OID de sensor do fabricante, comunidade "public" somente leitura).
    Para implementar: instalar `pysnmp`, fazer GET no OID do equipamento e
    retornar o valor convertido. Por enquanto retorna None (não coletado),
    e o dashboard simplesmente não mostra temperatura nesses hosts.
    """
    # TODO(Silas): implementar coleta SNMP aqui, ex.:
    #   from pysnmp.hlapi import *  # getCmd(..., ObjectType(ObjectIdentity(OID)))
    return None
