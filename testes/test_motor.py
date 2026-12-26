import json
import tempfile
import unittest
from pathlib import Path

from protocolo09.acoes import Execucao
from protocolo09.auditoria import Auditoria, incidentes, ler
from protocolo09.checagens import Resultado
from protocolo09.config import montar
from protocolo09.motor import Motor


class Mundo:
    """Serviços, relógio e comandos falsos, para testar decisões sem esperar tempo real."""

    def __init__(self, *servicos, motor=None):
        self.pasta = tempfile.TemporaryDirectory()
        self.agora = 1000.0
        self.no_ar = {s["nome"]: True for s in servicos}
        self.executados = []
        self.conserta = True
        self.config = montar(
            {"motor": {"confirmacoes": 3, **(motor or {})}, "servico": list(servicos)},
            Path(self.pasta.name),
        )
        self.motor = None

    def ligar(self, agir=True):
        if self.motor:
            self.motor._registro.fechar()
        self.motor = Motor(
            self.config,
            Auditoria(self.config.auditoria),
            agir=agir,
            checar=lambda c: Resultado(self.no_ar[c["host"]], "teste", 1.0),
            executar=self._executar,
            relogio=lambda: self.agora,
            dormir=self._passar,
        )
        return self

    def _passar(self, segundos):
        self.agora += segundos

    def _executar(self, comando, limite):
        self.executados.append(comando[-1])
        if self.conserta:
            self.no_ar[comando[-1]] = True
        return Execucao(0, "")

    def rodadas(self, quantas=1):
        for _ in range(quantas):
            self.motor.rodada()
            self.agora += 10

    def eventos(self, servico=None):
        return [r["evento"] for r in ler(self.config.auditoria)
                if servico in (None, r["servico"])]

    def estado(self, nome):
        return self.motor.situacao[nome].estado

    def fechar(self):
        self.motor._registro.fechar()
        self.pasta.cleanup()


def servico(nome, depende_de=None, acao=True, **ajustes):
    item = {"nome": nome, "checagem": {"tipo": "tcp", "host": nome, "porta": 1}}
    if acao:
        item["acao"] = {"comando": ["reiniciar", nome], "espera": 1, **ajustes}
    if depende_de:
        item["depende_de"] = depende_de
    return item


class TesteMotor(unittest.TestCase):
    def mundo(self, *servicos, agir=True, **motor):
        mundo = Mundo(*servicos, motor=motor).ligar(agir)
        self.addCleanup(mundo.fechar)
        return mundo

    def test_oscilacao_curta_nao_gera_acao(self):
        m = self.mundo(servico("web"))
        for no_ar in (False, False, True, False, False, True):
            m.no_ar["web"] = no_ar
            m.rodadas()
        self.assertEqual(m.executados, [])
        self.assertEqual(m.eventos(), [])

    def test_age_na_terceira_falha_e_confere_se_voltou(self):
        m = self.mundo(servico("web"))
        m.no_ar["web"] = False
        m.rodadas(2)
        self.assertEqual(m.executados, [])
        m.rodadas()
        self.assertEqual(m.executados, ["web"])
        self.assertEqual(
            m.eventos(), ["falha_confirmada", "acao_iniciada", "acao_concluida", "recuperado"]
        )
        ultimo = list(ler(m.config.auditoria))[-1]
        self.assertEqual((ultimo["por"], ultimo["fora_s"]), ("protocolo09", 21.0))

    def test_modo_observar_registra_uma_vez_e_nao_executa(self):
        m = self.mundo(servico("web"), agir=False)
        m.no_ar["web"] = False
        m.rodadas(8)
        self.assertEqual(m.executados, [])
        self.assertEqual(m.eventos(), ["falha_confirmada", "acao_proposta"])

    def test_comando_com_codigo_zero_nao_basta(self):
        m = self.mundo(servico("web", tentativas=2))
        m.no_ar["web"], m.conserta = False, False
        m.rodadas(10)
        self.assertEqual(m.executados, ["web", "web"])
        self.assertEqual(m.eventos().count("acao_sem_efeito"), 2)
        self.assertEqual(m.eventos()[-1], "escalado")
        self.assertEqual(m.estado("web"), "escalado")

    def test_reiniciar_o_motor_nao_zera_o_limite_de_tentativas(self):
        m = self.mundo(servico("web", tentativas=2))
        m.no_ar["web"], m.conserta = False, False
        m.rodadas(6)
        m.ligar().rodadas(6)
        self.assertEqual(m.executados, ["web", "web"])

    def test_queda_que_volta_toda_hora_vai_para_uma_pessoa(self):
        m = self.mundo(servico("web", tentativas=2))
        for _ in range(3):
            m.no_ar["web"] = False
            m.rodadas(4)
        self.assertEqual(m.executados, ["web", "web"])
        self.assertEqual(m.eventos().count("recuperado"), 2)
        self.assertEqual(m.estado("web"), "escalado")
        self.assertEqual(list(ler(m.config.auditoria))[-1]["motivo"], "já agiu 2x em 60 min")

    def test_tentativas_voltam_depois_da_janela(self):
        m = self.mundo(servico("web", tentativas=1, janela=100))
        m.no_ar["web"], m.conserta = False, False
        m.rodadas(5)
        self.assertEqual(len(m.executados), 1)
        m.agora += 100
        m.rodadas()
        self.assertEqual(len(m.executados), 2)

    def test_dependente_espera_a_causa_voltar(self):
        m = self.mundo(servico("roteador", acao=False), servico("web", "roteador"))
        m.no_ar.update(roteador=False, web=False)
        m.rodadas(6)
        self.assertEqual(m.executados, [])
        self.assertEqual(m.estado("web"), "consequencia")
        m.no_ar["roteador"] = True
        m.rodadas(3)
        self.assertEqual(m.executados, [], "precisa dar tempo de o serviço voltar junto")
        m.rodadas()
        self.assertEqual(m.executados, ["web"])

    def test_dependencia_em_cadeia_aponta_a_causa_mais_acima(self):
        m = self.mundo(
            servico("link", acao=False), servico("vpn", "link"), servico("erp", "vpn")
        )
        m.no_ar.update(link=False, vpn=False, erp=False)
        m.rodadas(3)
        self.assertEqual(m.motor.situacao["erp"].causa, "link")

    def test_freio_geral_quando_tudo_cai_junto(self):
        m = self.mundo(servico("a"), servico("b"), servico("c"), freio_geral=3)
        m.no_ar.update(a=False, b=False, c=False)
        m.rodadas(6)
        self.assertEqual(m.executados, [])
        self.assertEqual(m.eventos("a"), ["falha_confirmada", "freio_geral"])

    def test_sem_dado_nao_conta_como_queda(self):
        m = self.mundo(servico("web"))
        m.no_ar["web"] = None
        m.rodadas(8)
        self.assertEqual(m.executados, [])
        self.assertEqual(m.eventos(), ["sem_dado"])

    def test_sem_dado_no_meio_do_incidente_segura_a_acao(self):
        m = self.mundo(servico("web"))
        m.no_ar["web"] = False
        m.rodadas(2)
        m.no_ar["web"] = None
        m.rodadas(5)
        self.assertEqual(m.executados, [])
        m.no_ar["web"] = False
        m.rodadas()
        self.assertEqual(m.executados, ["web"])

    def test_sem_dado_entre_tentativas_nao_repete_a_acao(self):
        m = self.mundo(servico("web", tentativas=2))
        m.no_ar["web"], m.conserta = False, False
        m.rodadas(3)
        m.no_ar["web"] = None
        m.rodadas(5)
        self.assertEqual(m.executados, ["web"])

    def test_volta_sozinho_e_registrada_como_externa(self):
        m = self.mundo(servico("web", acao=False))
        m.no_ar["web"] = False
        m.rodadas(4)
        m.no_ar["web"] = True
        m.rodadas()
        lista = incidentes(ler(m.config.auditoria))
        self.assertEqual([(i.por, i.duracao) for i in lista], [("externo", 40.0)])

    def test_foto_do_estado_para_o_painel(self):
        m = self.mundo(servico("web"))
        m.rodadas(2)
        foto = json.loads(m.config.estado.read_text(encoding="utf-8"))
        self.assertEqual(foto["modo"], "agir")
        self.assertEqual(foto["servicos"][0]["estado"], "ok")
        self.assertEqual(foto["servicos"][0]["historico"], [True, True])


if __name__ == "__main__":
    unittest.main()
