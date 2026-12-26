"""Checagens de serviço.

O resultado tem três valores: True (respondeu), False (falhou) e None (não deu
para saber). O None existe porque "o Zabbix não respondeu" é diferente de "o
serviço caiu", e só o segundo caso autoriza uma ação.
"""

from __future__ import annotations

import json
import os
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

# Checagem não passa pelo proxy do ambiente: o objetivo é medir o caminho direto.
_abrir = urllib.request.build_opener(urllib.request.ProxyHandler({})).open


@dataclass(frozen=True)
class Resultado:
    ok: bool | None
    detalhe: str
    ms: float | None = None


def checar(checagem: dict[str, Any]) -> Resultado:
    inicio = time.perf_counter()
    ok, detalhe = _TIPOS[checagem["tipo"]](checagem, float(checagem.get("limite", 3.0)))
    ms = round((time.perf_counter() - inicio) * 1000, 1) if ok else None
    return Resultado(ok, detalhe, ms)


def _tcp(c: dict[str, Any], limite: float) -> tuple[bool | None, str]:
    alvo = f"{c['host']}:{c['porta']}"
    try:
        with socket.create_connection((c["host"], int(c["porta"])), timeout=limite):
            return True, f"{alvo} aceitou conexão"
    except socket.gaierror as erro:
        # Nome que não resolve é problema de DNS, e reiniciar o serviço não corrige DNS.
        return None, f"{c['host']} não resolveu no DNS ({erro.strerror})"
    except TimeoutError:
        return False, f"{alvo} não respondeu em {limite:g} s"
    except OSError as erro:
        return False, f"{alvo}: {erro.strerror or erro}"


def _http(c: dict[str, Any], limite: float) -> tuple[bool | None, str]:
    esperado = int(c.get("status", 200))
    try:
        with _abrir(c["url"], timeout=limite) as resposta:
            status, corpo = resposta.status, resposta.read(65536)
    except urllib.error.HTTPError as erro:
        status, corpo = erro.code, b""
    except urllib.error.URLError as erro:
        if isinstance(erro.reason, socket.gaierror):
            return None, f"{c['url']}: o nome não resolveu no DNS"
        return False, f"{c['url']}: {getattr(erro.reason, 'strerror', None) or erro.reason}"
    except (TimeoutError, OSError) as erro:
        return False, f"{c['url']}: {erro}"
    if status != esperado:
        return False, f"HTTP {status}, esperado {esperado}"
    if (texto := c.get("contem")) and texto.encode() not in corpo:
        return False, f"HTTP {status}, mas sem o texto '{texto}' na página"
    return True, f"HTTP {status}"


def _zabbix(c: dict[str, Any], limite: float) -> tuple[bool | None, str]:
    """Usa o Zabbix como fonte: há problema aberto neste host?"""
    variavel = c.get("token_env", "ZABBIX_TOKEN")
    token = os.environ.get(variavel)
    if not token:
        return None, f"variável {variavel} vazia"
    try:
        hosts = _api(c["url"], token, limite, "host.get",
                     {"output": ["hostid"], "filter": {"host": [c["host"]]}})
        if not hosts:
            return None, f"host '{c['host']}' não existe ou o token não enxerga"
        problemas = _api(c["url"], token, limite, "problem.get",
                         {"output": ["name"], "hostids": [hosts[0]["hostid"]]})
    except (OSError, ValueError, KeyError) as erro:
        return None, f"API do Zabbix indisponível: {erro}"
    gatilho = c.get("gatilho", "").lower()
    abertos = [p["name"] for p in problemas if gatilho in p["name"].lower()]
    if abertos:
        return False, f"problema aberto no Zabbix: {abertos[0]}"
    return True, "sem problema aberto no Zabbix"


def _api(url: str, token: str, limite: float, metodo: str, parametros: dict) -> list:
    pedido = urllib.request.Request(
        url,
        data=json.dumps(
            {"jsonrpc": "2.0", "id": 1, "method": metodo, "params": parametros}
        ).encode(),
        headers={
            "Content-Type": "application/json-rpc",
            "Authorization": f"Bearer {token}",
        },
    )
    with _abrir(pedido, timeout=limite) as resposta:
        corpo = json.load(resposta)
    if "error" in corpo:
        raise ValueError(corpo["error"].get("data") or corpo["error"].get("message"))
    return corpo["result"]


_TIPOS = {"tcp": _tcp, "http": _http, "zabbix": _zabbix}
