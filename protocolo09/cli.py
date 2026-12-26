"""Linha de comando: conferir, vigiar e auditoria."""

from __future__ import annotations

import argparse
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

from . import __version__, auditoria
from .checagens import checar
from .config import ErroConfig, carregar
from .motor import Motor

FRASES = {
    "sem_dado": "sem dado: {detalhe}",
    "falha_confirmada": "FALHA confirmada em {checagens} checagens: {detalhe}",
    "suprimido": "não age: é consequência de '{causa}'",
    "freio_geral": "FREIO GERAL: {falhas_simultaneas} falhas ao mesmo tempo, nenhuma ação",
    "acao_proposta": "faria: {comando}  (modo observar)",
    "acao_iniciada": "agindo: {comando}",
    "acao_concluida": "comando terminou com código {codigo}",
    "acao_sem_efeito": "não voltou: {detalhe}",
    "escalado": "ESCALADO para uma pessoa: {motivo}",
    "recuperado": "RECUPERADO por {por}, {fora_s:.1f} s fora",
}


def main(argumentos: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="protocolo09", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    comandos = parser.add_subparsers(dest="comando", required=True)

    p = comandos.add_parser("conferir", help="valida a configuração e checa uma vez, sem agir")
    p.add_argument("config")
    p.set_defaults(funcao=_conferir)

    p = comandos.add_parser("vigiar", help="roda o ciclo; só age com --agir")
    p.add_argument("config")
    p.add_argument("--agir", action="store_true", help="executa as ações de verdade")
    p.add_argument("--rodadas", type=int, default=0, help="para depois de N rodadas")
    p.set_defaults(funcao=_vigiar)

    p = comandos.add_parser("auditoria", help="confere a corrente e resume os incidentes")
    p.add_argument("arquivo", type=Path)
    p.set_defaults(funcao=_auditoria)

    opcoes = parser.parse_args(argumentos)
    try:
        return opcoes.funcao(opcoes)
    except (ErroConfig, auditoria.EmUso, auditoria.CorrenteQuebrada, FileNotFoundError) as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2


def _conferir(opcoes) -> int:
    config = carregar(opcoes.config)
    largura = max(len(s.nome) for s in config.servicos)
    algum_ruim = False
    for servico in config.servicos:
        r = checar(servico.checagem)
        rotulo = {True: "ok", False: "FALHA", None: "sem dado"}[r.ok]
        tempo = f"{r.ms:.0f} ms" if r.ms is not None else ""
        print(f"{servico.nome:<{largura}}  {rotulo:<8}  {tempo:>8}  {r.detalhe}")
        algum_ruim |= r.ok is not True
    return 1 if algum_ruim else 0


def _vigiar(opcoes) -> int:
    config = carregar(opcoes.config)
    registro = auditoria.Auditoria(config.auditoria)
    motor = Motor(config, registro, agir=opcoes.agir, avisar=_mostrar)
    modo = "agir" if opcoes.agir else "observar (use --agir para executar)"
    print(f"{len(config.servicos)} serviços, modo {modo}", flush=True)
    rodadas = 0
    try:
        while True:
            comeco = time.monotonic()
            motor.rodada()
            rodadas += 1
            if rodadas == opcoes.rodadas:
                break
            time.sleep(max(0.0, config.intervalo - (time.monotonic() - comeco)))
    except KeyboardInterrupt:
        print("\nencerrado")
    finally:
        registro.fechar()
    return 0


def _mostrar(r: dict) -> None:
    dados = {**r, "comando": " ".join(r.get("comando", []))}
    hora = datetime.fromtimestamp(r["em"]).strftime("%H:%M:%S")
    print(f"{hora}  {r['servico']:<14}  {FRASES[r['evento']].format(**dados)}", flush=True)


def _auditoria(opcoes) -> int:
    registros = list(auditoria.ler(opcoes.arquivo))
    lista = auditoria.incidentes(registros)
    raizes = [i for i in lista if not i.causa]
    fechados = [i for i in raizes if i.fim is not None]
    print(f"{len(registros)} registros, corrente íntegra")
    print(f"incidentes: {len(raizes)}, em aberto: {len(raizes) - len(fechados)}")
    print(f"quedas por consequência: {len(lista) - len(raizes)}")
    if fechados:
        media = sum(i.duracao for i in fechados) / len(fechados)
        sozinhos = sum(i.por == "protocolo09" for i in fechados)
        print(f"tempo médio fora: {media:.1f} s")
        print(f"recuperados pelo motor: {sozinhos} de {len(fechados)}")
    repetidos = [(n, q) for n, q in Counter(i.servico for i in raizes).most_common() if q > 1]
    if repetidos:
        print("reincidentes: " + ", ".join(f"{nome} ({vezes}x)" for nome, vezes in repetidos))
    return 0
