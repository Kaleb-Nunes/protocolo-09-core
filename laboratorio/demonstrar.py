"""Derruba serviços reais nesta máquina e deixa o motor trabalhar.

São três processos HTTP em portas livres. Nada é simulado: o serviço morre, a
porta fecha e só volta se o comando de correção funcionar.
"""

import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from laboratorio import servico  # noqa: E402
from protocolo09 import auditoria  # noqa: E402
from protocolo09.cli import _mostrar, main  # noqa: E402
from protocolo09.config import montar  # noqa: E402
from protocolo09.motor import Motor  # noqa: E402

PORTAS = {"gateway": 18090, "site": 18091, "api": 18092}


def cadastro(nome: str, depende_de: str | None = None) -> dict:
    item = {
        "nome": nome,
        "checagem": {"tipo": "http", "url": f"http://127.0.0.1:{PORTAS[nome]}/", "limite": 1},
        "acao": {
            "comando": [sys.executable, servico.__file__, "iniciar", nome, str(PORTAS[nome])],
            "espera": 0.6,
        },
    }
    return item | ({"depende_de": depende_de} if depende_de else {})


def rodar(motor: Motor, ate, limite: float = 20) -> None:
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        motor.rodada()
        if ate():
            return
        time.sleep(motor.config.intervalo)
    raise SystemExit("o laboratório não terminou no tempo esperado")


def todos_no_ar(motor: Motor) -> bool:
    return all(s.estado == "ok" for s in motor.situacao.values())


def laboratorio(pasta: Path) -> int:
    config = montar(
        {
            "motor": {"intervalo": 0.5, "confirmacoes": 3},
            "servico": [cadastro("gateway"), cadastro("site", "gateway"), cadastro("api")],
        },
        pasta,
    )
    for nome, porta in PORTAS.items():
        servico.iniciar(nome, porta)
    time.sleep(0.6)
    registro = auditoria.Auditoria(config.auditoria)

    print("\n1. A api cai e o motor está em modo observar")
    observador = Motor(config, registro, avisar=_mostrar)
    rodar(observador, lambda: todos_no_ar(observador))
    servico.parar("api")
    rodar(observador, lambda: observador.situacao["api"].anotado is not None)

    print("\n2. Mesma queda, agora com permissão para agir")
    motor = Motor(config, registro, agir=True, avisar=_mostrar)
    rodar(motor, lambda: todos_no_ar(motor))

    print("\n3. Caem o gateway e o site que depende dele")
    servico.parar("gateway")
    servico.parar("site")
    rodar(motor, lambda: todos_no_ar(motor))

    registro.fechar()
    print("\nAuditoria")
    return main(["auditoria", str(config.auditoria)])


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as pasta:
        try:
            codigo = laboratorio(Path(pasta))
        finally:
            for nome in PORTAS:
                servico.parar(nome)
    raise SystemExit(codigo)
