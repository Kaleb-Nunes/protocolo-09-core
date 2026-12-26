"""Rede, processo e disco de verdade, sem nada falso no meio."""

import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from laboratorio import servico
from protocolo09.acoes import executar
from protocolo09.auditoria import Auditoria, incidentes, ler
from protocolo09.checagens import checar
from protocolo09.config import montar
from protocolo09.motor import Motor


def porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class ServidorFalso:
    def __init__(self, responder):
        class Pagina(BaseHTTPRequestHandler):
            def do_GET(self):
                self._enviar(*responder(self, None))

            def do_POST(self):
                corpo = self.rfile.read(int(self.headers["Content-Length"]))
                self._enviar(*responder(self, json.loads(corpo)))

            def _enviar(self, status, corpo):
                self.send_response(status)
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)

            def log_message(self, *_):
                pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Pagina)
        self.url = f"http://127.0.0.1:{self.http.server_port}/"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def fechar(self):
        self.http.shutdown()
        self.http.server_close()


class TesteChecagens(unittest.TestCase):
    def servidor(self, responder):
        s = ServidorFalso(responder)
        self.addCleanup(s.fechar)
        return s

    def test_tcp(self):
        s = self.servidor(lambda *_: (200, b""))
        self.assertTrue(checar({"tipo": "tcp", "host": "127.0.0.1",
                                "porta": s.http.server_port}).ok)
        self.assertIs(checar({"tipo": "tcp", "host": "127.0.0.1",
                              "porta": porta_livre()}).ok, False)

    def test_nome_que_nao_resolve_e_sem_dado(self):
        r = checar({"tipo": "tcp", "host": "nao-existe.invalid", "porta": 80})
        self.assertIsNone(r.ok)

    def test_http_confere_status_e_conteudo(self):
        s = self.servidor(lambda pedido, _: (503, b"") if "erro" in pedido.path
                          else (200, b"painel de pedidos"))
        base = {"tipo": "http", "url": s.url}
        self.assertTrue(checar(base).ok)
        self.assertTrue(checar(base | {"contem": "pedidos"}).ok)
        self.assertIs(checar(base | {"contem": "estoque"}).ok, False)
        self.assertIs(checar(base | {"url": s.url + "erro"}).ok, False)
        self.assertTrue(checar(base | {"url": s.url + "erro", "status": 503}).ok)

    def test_zabbix_so_vira_falha_com_problema_aberto(self):
        problemas = []

        def api(pedido, corpo):
            if pedido.headers["Authorization"] != "Bearer segredo":
                return 200, json.dumps({"error": {"data": "Not authorized."}}).encode()
            existe = corpo["params"].get("filter", {}).get("host") != ["fantasma"]
            resultado = {"host.get": [{"hostid": "7"}] if existe else [],
                         "problem.get": problemas}[corpo["method"]]
            return 200, json.dumps({"result": resultado}).encode()

        s = self.servidor(api)
        c = {"tipo": "zabbix", "url": s.url, "host": "web", "gatilho": "HTTP"}
        with mock.patch.dict(os.environ, ZABBIX_TOKEN="segredo"):
            self.assertTrue(checar(c).ok)
            self.assertIsNone(checar(c | {"host": "fantasma"}).ok)
            problemas.append({"name": "Disco cheio"})
            self.assertTrue(checar(c).ok, "problema de outro gatilho não conta")
            problemas.append({"name": "http fora do ar"})
            self.assertIs(checar(c).ok, False)
        with mock.patch.dict(os.environ, ZABBIX_TOKEN="errado"):
            self.assertIsNone(checar(c).ok)
        with mock.patch.dict(os.environ, ZABBIX_TOKEN=""):
            self.assertIsNone(checar(c).ok)


class TesteAcoes(unittest.TestCase):
    def test_argumento_nao_passa_por_shell(self):
        with tempfile.TemporaryDirectory() as pasta:
            alvo = Path(pasta) / "invadido"
            r = executar((sys.executable, "-c", "import sys; print(sys.argv[1])",
                          f"; touch {alvo}"), 5)
            self.assertTrue(r.ok)
            self.assertIn("; touch", r.saida)
            self.assertFalse(alvo.exists())

    def test_comando_travado_morre_com_os_filhos(self):
        with tempfile.TemporaryDirectory() as pasta:
            marca = Path(pasta) / "filho"
            filho = f"import time; time.sleep(1.5); open({str(marca)!r}, 'w')"
            pai = f"import subprocess, sys; subprocess.run([sys.executable, '-c', {filho!r}])"
            inicio = time.monotonic()
            r = executar((sys.executable, "-c", pai), 0.5)
            self.assertIsNone(r.codigo)
            self.assertLess(time.monotonic() - inicio, 1.4)
            time.sleep(1.6)
            self.assertFalse(marca.exists())

    def test_programa_inexistente(self):
        self.assertIsNone(executar(("programa-que-nao-existe",), 1).codigo)


class TesteCicloCompleto(unittest.TestCase):
    def test_processo_morto_volta_a_responder(self):
        porta, nome = porta_livre(), f"teste-{os.getpid()}"
        with tempfile.TemporaryDirectory() as pasta:
            config = montar({
                "motor": {"intervalo": 0.1, "confirmacoes": 2},
                "servico": [{
                    "nome": "web",
                    "checagem": {"tipo": "http", "url": f"http://127.0.0.1:{porta}/", "limite": 1},
                    "acao": {"comando": [sys.executable, servico.__file__, "iniciar", nome,
                                         str(porta)], "espera": 0.8},
                }],
            }, Path(pasta))
            self.addCleanup(servico.parar, nome)
            self.assertIs(checar(config.servicos[0].checagem).ok, False)
            registro = Auditoria(config.auditoria)
            motor = Motor(config, registro, agir=True)
            motor.rodada()
            motor.rodada()
            registro.fechar()
            self.assertTrue(checar(config.servicos[0].checagem).ok)
            self.assertEqual([i.por for i in incidentes(ler(config.auditoria))], ["protocolo09"])


if __name__ == "__main__":
    unittest.main()
