"""Execução do comando de correção."""

from __future__ import annotations

import os
import signal
import subprocess
from dataclasses import dataclass

LIMITE_SAIDA = 400


@dataclass(frozen=True)
class Execucao:
    codigo: int | None
    saida: str

    @property
    def ok(self) -> bool:
        return self.codigo == 0


def executar(comando: tuple[str, ...], limite: float) -> Execucao:
    """Roda sem shell e, se passar do limite, encerra o comando e os filhos dele."""
    try:
        processo = subprocess.Popen(
            comando,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    except OSError as erro:
        return Execucao(None, f"não iniciou: {erro.strerror or erro}")
    try:
        saida, _ = processo.communicate(timeout=limite)
    except subprocess.TimeoutExpired:
        _encerrar_grupo(processo)
        processo.communicate()
        return Execucao(None, f"passou de {limite:g} s e foi encerrado")
    return Execucao(processo.returncode, _resumir(saida))


def _encerrar_grupo(processo: subprocess.Popen) -> None:
    if hasattr(os, "killpg"):
        try:
            os.killpg(processo.pid, signal.SIGKILL)
            return
        except ProcessLookupError:
            return
    processo.kill()


def _resumir(saida: bytes) -> str:
    texto = saida.decode("utf-8", errors="replace").strip()
    return texto if len(texto) <= LIMITE_SAIDA else texto[-LIMITE_SAIDA:]
