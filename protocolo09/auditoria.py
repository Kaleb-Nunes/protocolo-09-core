"""Registro do que o motor viu, decidiu e fez.

Cada linha leva o hash da anterior. Editar ou apagar uma linha no meio quebra a
corrente. Cortar o fim do arquivo não quebra: para isso, copie o log para outra
máquina.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

INICIO = "0" * 64


class EmUso(RuntimeError):
    """Outro motor já está usando este arquivo."""


class CorrenteQuebrada(RuntimeError):
    """O arquivo foi alterado depois de gravado."""


@dataclass(frozen=True)
class Incidente:
    servico: str
    inicio: float
    fim: float | None = None
    por: str | None = None
    causa: str | None = None

    @property
    def duracao(self) -> float | None:
        return None if self.fim is None else self.fim - self.inicio


class Auditoria:
    def __init__(self, caminho: Path):
        self.caminho = Path(caminho)
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        self._arquivo = self.caminho.open("a", encoding="utf-8")
        _travar(self._arquivo)
        self._seq, self._ultimo = 0, INICIO
        try:
            for registro in ler(self.caminho):
                self._seq, self._ultimo = registro["seq"], registro["hash"]
        except CorrenteQuebrada:
            self._arquivo.close()
            raise

    def registrar(self, evento: str, servico: str, em: float, **dados: Any) -> dict:
        registro = {
            "seq": self._seq + 1,
            "em": round(em, 3),
            "hora": datetime.fromtimestamp(em, timezone.utc).isoformat(timespec="milliseconds"),
            "evento": evento,
            "servico": servico,
            **dados,
            "anterior": self._ultimo,
        }
        registro["hash"] = _hash(registro)
        self._arquivo.write(json.dumps(registro, ensure_ascii=False) + "\n")
        self._arquivo.flush()
        os.fsync(self._arquivo.fileno())
        self._seq, self._ultimo = registro["seq"], registro["hash"]
        return registro

    def fechar(self) -> None:
        self._arquivo.close()


def ler(caminho: Path) -> Iterator[dict]:
    """Percorre o log conferindo a corrente. Levanta CorrenteQuebrada na primeira quebra."""
    anterior, seq = INICIO, 0
    with Path(caminho).open(encoding="utf-8") as arquivo:
        for numero, linha in enumerate(arquivo, start=1):
            try:
                registro = json.loads(linha)
                guardado = registro.pop("hash")
                intacto = registro["anterior"] == anterior and registro["seq"] == seq + 1
            except (ValueError, KeyError, AttributeError):
                raise CorrenteQuebrada(f"linha {numero} ilegível") from None
            if not intacto or _hash(registro) != guardado:
                raise CorrenteQuebrada(f"linha {numero} foi alterada ou falta a anterior")
            anterior, seq = guardado, registro["seq"]
            yield {**registro, "hash": guardado}


def incidentes(registros: Iterable[dict]) -> list[Incidente]:
    """Junta os registros em incidentes. O que tem causa é consequência de outro."""
    abertos: dict[str, Incidente] = {}
    lista: list[Incidente] = []
    for r in registros:
        nome = r["servico"]
        if r["evento"] == "falha_confirmada":
            abertos.setdefault(nome, Incidente(nome, r["desde"]))
        elif r["evento"] == "suprimido" and nome in abertos:
            abertos[nome] = replace(abertos[nome], causa=r["causa"])
        elif r["evento"] == "recuperado" and nome in abertos:
            lista.append(replace(abertos.pop(nome), fim=r["em"], por=r["por"]))
    return sorted([*lista, *abertos.values()], key=lambda i: i.inicio)


def _hash(registro: dict) -> str:
    corpo = json.dumps(registro, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(corpo.encode()).hexdigest()


def _travar(arquivo) -> None:
    try:
        import fcntl
    except ImportError:  # Windows não tem fcntl; ali a trava não existe.
        return
    try:
        fcntl.flock(arquivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        arquivo.close()
        raise EmUso("já existe um motor rodando com este arquivo de auditoria") from None
