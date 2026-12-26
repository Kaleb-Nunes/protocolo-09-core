"""Leitura e validação do arquivo TOML.

Um erro de configuração aqui pode reiniciar o serviço errado, então chave
desconhecida é erro, e não aviso.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

CAMPOS_CHECAGEM = {
    "tcp": ({"host", "porta"}, {"limite"}),
    "http": ({"url"}, {"limite", "status", "contem"}),
    "zabbix": ({"url", "host"}, {"limite", "gatilho", "token_env"}),
}


class ErroConfig(ValueError):
    """Configuração inválida. A mensagem diz qual serviço e qual campo."""


@dataclass(frozen=True)
class Acao:
    comando: tuple[str, ...]
    limite: float = 30.0
    tentativas: int = 2
    janela: float = 3600.0
    espera: float = 5.0


@dataclass(frozen=True)
class Servico:
    nome: str
    checagem: dict[str, Any]
    acao: Acao | None = None
    depende_de: str | None = None


@dataclass(frozen=True)
class Config:
    servicos: tuple[Servico, ...]
    intervalo: float = 10.0
    confirmacoes: int = 3
    freio_geral: int = 3
    auditoria: Path = Path("auditoria.jsonl")
    estado: Path = Path("estado.json")


def carregar(caminho: str | Path) -> Config:
    caminho = Path(caminho)
    try:
        dados = tomllib.loads(caminho.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ErroConfig(f"arquivo não encontrado: {caminho}") from None
    except tomllib.TOMLDecodeError as erro:
        raise ErroConfig(f"TOML inválido em {caminho}: {erro}") from None
    return montar(dados, caminho.parent)


def montar(dados: dict[str, Any], base: Path = Path(".")) -> Config:
    _so_aceita(dados, {"motor", "servico"}, "raiz do arquivo")
    motor = dados.get("motor", {})
    _so_aceita(
        motor,
        {"intervalo", "confirmacoes", "freio_geral", "auditoria", "estado"},
        "[motor]",
    )
    servicos = tuple(_servico(item) for item in dados.get("servico", []))
    if not servicos:
        raise ErroConfig("nenhum [[servico]] cadastrado")
    _conferir_nomes_e_dependencias(servicos)
    return Config(
        servicos=servicos,
        intervalo=_numero(motor, "intervalo", 10.0, 0.05, "[motor]"),
        confirmacoes=int(_numero(motor, "confirmacoes", 3, 1, "[motor]")),
        freio_geral=int(_numero(motor, "freio_geral", 3, 1, "[motor]")),
        auditoria=base / motor.get("auditoria", "auditoria.jsonl"),
        estado=base / motor.get("estado", "estado.json"),
    )


def _servico(item: dict[str, Any]) -> Servico:
    nome = item.get("nome")
    if not isinstance(nome, str) or not nome.strip():
        raise ErroConfig("todo [[servico]] precisa de nome")
    onde = f"serviço '{nome}'"
    _so_aceita(item, {"nome", "checagem", "acao", "depende_de"}, onde)
    checagem = item.get("checagem")
    if not isinstance(checagem, dict):
        raise ErroConfig(f"{onde}: falta a checagem")
    tipo = checagem.get("tipo")
    if tipo not in CAMPOS_CHECAGEM:
        aceitos = ", ".join(CAMPOS_CHECAGEM)
        raise ErroConfig(f"{onde}: tipo de checagem '{tipo}' não existe ({aceitos})")
    obrigatorios, opcionais = CAMPOS_CHECAGEM[tipo]
    _so_aceita(checagem, {"tipo"} | obrigatorios | opcionais, f"{onde}, checagem")
    if faltando := obrigatorios - checagem.keys():
        raise ErroConfig(f"{onde}: checagem {tipo} sem {', '.join(sorted(faltando))}")
    return Servico(
        nome=nome,
        checagem=dict(checagem),
        acao=_acao(item["acao"], onde) if "acao" in item else None,
        depende_de=item.get("depende_de"),
    )


def _acao(item: dict[str, Any], onde: str) -> Acao:
    onde = f"{onde}, ação"
    _so_aceita(item, {"comando", "limite", "tentativas", "janela", "espera"}, onde)
    comando = item.get("comando")
    if (
        not isinstance(comando, list)
        or not comando
        or not all(isinstance(parte, str) and parte for parte in comando)
    ):
        raise ErroConfig(
            f'{onde}: comando precisa ser uma lista, como ["systemctl", "restart", "nginx"]'
        )
    return Acao(
        comando=tuple(comando),
        limite=_numero(item, "limite", 30.0, 0.1, onde),
        tentativas=int(_numero(item, "tentativas", 2, 1, onde)),
        janela=_numero(item, "janela", 3600.0, 1, onde),
        espera=_numero(item, "espera", 5.0, 0, onde),
    )


def _conferir_nomes_e_dependencias(servicos: tuple[Servico, ...]) -> None:
    por_nome = {s.nome: s for s in servicos}
    if len(por_nome) != len(servicos):
        raise ErroConfig("há dois serviços com o mesmo nome")
    for servico in servicos:
        visitados = {servico.nome}
        atual = servico
        while atual.depende_de:
            if atual.depende_de not in por_nome:
                raise ErroConfig(
                    f"serviço '{atual.nome}': depende_de aponta para "
                    f"'{atual.depende_de}', que não existe"
                )
            if atual.depende_de in visitados:
                raise ErroConfig(f"dependência em círculo a partir de '{servico.nome}'")
            visitados.add(atual.depende_de)
            atual = por_nome[atual.depende_de]


def _so_aceita(item: dict[str, Any], aceitos: set[str], onde: str) -> None:
    if estranhos := item.keys() - aceitos:
        raise ErroConfig(f"{onde}: campo desconhecido {', '.join(sorted(estranhos))}")


def _numero(
    item: dict[str, Any], chave: str, padrao: float, minimo: float, onde: str
) -> float:
    valor = item.get(chave, padrao)
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or valor < minimo:
        raise ErroConfig(f"{onde}: {chave} precisa ser um número a partir de {minimo}")
    return valor
