"""Serviço HTTP de verdade para o motor derrubar e levantar no laboratório.

uso: servico.py iniciar|parar|atender NOME PORTA
"""

import os
import signal
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def arquivo_pid(nome: str) -> Path:
    return Path(tempfile.gettempdir()) / f"protocolo09-{nome}.pid"


def iniciar(nome: str, porta: int) -> None:
    processo = subprocess.Popen(
        [sys.executable, __file__, "atender", nome, str(porta)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    arquivo_pid(nome).write_text(str(processo.pid))
    print(f"{nome} iniciado na porta {porta}, pid {processo.pid}")


def parar(nome: str) -> None:
    try:
        os.kill(int(arquivo_pid(nome).read_text()), signal.SIGTERM)
    except (FileNotFoundError, ProcessLookupError):
        pass
    arquivo_pid(nome).unlink(missing_ok=True)


def atender(nome: str, porta: int) -> None:
    class Pagina(BaseHTTPRequestHandler):
        def do_GET(self):
            corpo = f"{nome} no ar\n".encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

        def log_message(self, *_):
            pass

    ThreadingHTTPServer(("127.0.0.1", porta), Pagina).serve_forever()


if __name__ == "__main__":
    acao, nome, porta = sys.argv[1], sys.argv[2], int(sys.argv[3])
    if acao == "iniciar":
        iniciar(nome, porta)
    elif acao == "parar":
        parar(nome)
    elif acao == "atender":
        atender(nome, porta)
