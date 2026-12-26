"""O ciclo: checar, confirmar, decidir, agir e verificar."""

from __future__ import annotations

import json
import os
import time
from collections import deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from . import acoes, auditoria, checagens
from .checagens import Resultado
from .config import Config, Servico


@dataclass
class Situacao:
    falhas: int = 0
    desde: float | None = None
    confirmada: bool = False
    estado: str = "sem_dado"
    causa: str | None = None
    carencia: int = 0
    ultimo: Resultado | None = None
    anotado: tuple | None = None
    historico: deque = field(default_factory=lambda: deque(maxlen=60))


class Motor:
    """Com agir=False (o padrão) o motor só registra o que faria."""

    def __init__(
        self,
        config: Config,
        registro: auditoria.Auditoria,
        *,
        agir: bool = False,
        checar: Callable[[dict], Resultado] = checagens.checar,
        executar: Callable[[tuple[str, ...], float], acoes.Execucao] = acoes.executar,
        relogio: Callable[[], float] = time.time,
        dormir: Callable[[float], None] = time.sleep,
        avisar: Callable[[dict], None] = lambda registro: None,
    ):
        self.config = config
        self.agir = agir
        self.servicos = {s.nome: s for s in config.servicos}
        self.situacao = {nome: Situacao() for nome in self.servicos}
        self._registro = registro
        self._checar, self._executar = checar, executar
        self._relogio, self._dormir, self._avisar = relogio, dormir, avisar
        self._tentativas = self._recuperar_tentativas()

    def _recuperar_tentativas(self) -> dict[str, list[float]]:
        """Relê o log para que reiniciar o motor não zere o limite de tentativas."""
        tentativas: dict[str, list[float]] = {nome: [] for nome in self.servicos}
        for r in auditoria.ler(self._registro.caminho):
            if r["evento"] == "acao_iniciada" and r["servico"] in tentativas:
                tentativas[r["servico"]].append(r["em"])
        return tentativas

    def rodada(self) -> None:
        nomes = list(self.servicos)
        with ThreadPoolExecutor(max_workers=min(16, len(nomes))) as fila:
            resultados = fila.map(self._checar, (self.servicos[n].checagem for n in nomes))
        for nome, resultado in zip(nomes, resultados):
            self._atualizar(nome, resultado)

        confirmadas = [n for n in nomes if self.situacao[n].confirmada]
        for nome in nomes:
            self.situacao[nome].causa = self._causa(nome)
        raizes = [n for n in confirmadas if not self.situacao[n].causa]
        freio = len(raizes) >= self.config.freio_geral
        for nome in confirmadas:
            self._decidir(self.servicos[nome], freio, len(raizes))
        self._gravar_estado()

    def _atualizar(self, nome: str, resultado: Resultado) -> None:
        s = self.situacao[nome]
        s.ultimo = resultado
        s.historico.append(resultado.ok)
        if resultado.ok is None:
            # Sem dado não soma falha nem encerra incidente.
            if not s.confirmada:
                s.estado = "sem_dado"
            self._anotar(nome, "sem_dado", detalhe=resultado.detalhe)
        elif resultado.ok:
            if s.confirmada:
                self._recuperado(nome, por="externo")
            self._limpar(s)
        else:
            s.falhas += 1
            s.desde = s.desde or self._relogio()
            if not s.confirmada:
                s.estado = "suspeita"
            if s.falhas == self.config.confirmacoes:
                s.confirmada, s.estado = True, "falha"
                self._gravar(nome, "falha_confirmada", desde=round(s.desde, 3),
                             checagens=s.falhas, detalhe=resultado.detalhe)

    def _causa(self, nome: str) -> str | None:
        """O serviço mais acima na cadeia de dependência que também está falhando."""
        causa = None
        acima = self.servicos[nome].depende_de
        while acima:
            if self.situacao[acima].falhas:
                causa = acima
            acima = self.servicos[acima].depende_de
        return causa

    def _decidir(self, servico: Servico, freio: bool, raizes: int) -> None:
        nome, s = servico.nome, self.situacao[servico.nome]
        if s.ultimo.ok is None:
            return
        if s.causa:
            s.estado, s.carencia = "consequencia", self.config.confirmacoes
            self._anotar(nome, "suprimido", causa=s.causa)
        elif freio:
            s.estado, s.carencia = "falha", self.config.confirmacoes
            self._anotar(nome, "freio_geral", falhas_simultaneas=raizes)
        elif s.carencia:
            # A causa acabou de voltar. Dá tempo de este serviço voltar junto.
            s.estado, s.carencia = "falha", s.carencia - 1
        elif servico.acao is None:
            self._escalar(nome, "não há ação cadastrada")
        elif self._gastou_tentativas(servico):
            # Vale também para quedas que a ação resolveu: reiniciar toda hora esconde a causa.
            minutos = servico.acao.janela / 60
            self._escalar(nome, f"já agiu {servico.acao.tentativas}x em {minutos:g} min")
        elif not self.agir:
            s.estado = "falha"
            self._anotar(nome, "acao_proposta", comando=list(servico.acao.comando))
        else:
            self._corrigir(servico)

    def _corrigir(self, servico: Servico) -> None:
        nome, acao = servico.nome, servico.acao
        # Grava antes de executar: se o motor morrer no meio, a tentativa conta.
        inicio = self._gravar(nome, "acao_iniciada", comando=list(acao.comando))
        self._tentativas[nome].append(inicio["em"])
        execucao = self._executar(acao.comando, acao.limite)
        self._gravar(nome, "acao_concluida", codigo=execucao.codigo, saida=execucao.saida)
        self._dormir(acao.espera)
        resultado = self._checar(servico.checagem)
        self.situacao[nome].ultimo = resultado
        if resultado.ok:
            self._recuperado(nome, por="protocolo09")
            self._limpar(self.situacao[nome])
        else:
            self._gravar(nome, "acao_sem_efeito", detalhe=resultado.detalhe)

    def _gastou_tentativas(self, servico: Servico) -> bool:
        corte = self._relogio() - servico.acao.janela
        recentes = [em for em in self._tentativas[servico.nome] if em > corte]
        self._tentativas[servico.nome] = recentes
        return len(recentes) >= servico.acao.tentativas

    def _escalar(self, nome: str, motivo: str) -> None:
        self.situacao[nome].estado = "escalado"
        self._anotar(nome, "escalado", motivo=motivo)

    def _recuperado(self, nome: str, por: str) -> None:
        fora = round(self._relogio() - self.situacao[nome].desde, 3)
        self._gravar(nome, "recuperado", por=por, fora_s=fora)

    @staticmethod
    def _limpar(s: Situacao) -> None:
        s.falhas, s.desde, s.confirmada, s.anotado = 0, None, False, None
        s.estado, s.carencia = "ok", 0

    def _anotar(self, nome: str, evento: str, **dados) -> None:
        """Grava só quando a decisão muda, para o log não repetir a cada rodada."""
        s = self.situacao[nome]
        chave = (evento, dados.get("causa"), dados.get("motivo"))
        if s.anotado != chave:
            s.anotado = chave
            self._gravar(nome, evento, **dados)

    def _gravar(self, nome: str, evento: str, **dados) -> dict:
        registro = self._registro.registrar(evento, nome, self._relogio(), **dados)
        self._avisar(registro)
        return registro

    def _gravar_estado(self) -> None:
        """Foto da última rodada, para um painel ler. Troca atômica: nunca fica pela metade."""
        foto = {
            "atualizado_em": round(self._relogio(), 3),
            "intervalo": self.config.intervalo,
            "modo": "agir" if self.agir else "observar",
            "servicos": [
                {
                    "nome": nome,
                    "estado": s.estado,
                    "causa": s.causa,
                    "desde": s.desde,
                    "detalhe": s.ultimo.detalhe,
                    "ms": s.ultimo.ms,
                    "depende_de": self.servicos[nome].depende_de,
                    "historico": list(s.historico),
                }
                for nome, s in self.situacao.items()
            ],
        }
        temporario = self.config.estado.with_suffix(".tmp")
        temporario.write_text(json.dumps(foto, ensure_ascii=False), encoding="utf-8")
        os.replace(temporario, self.config.estado)
