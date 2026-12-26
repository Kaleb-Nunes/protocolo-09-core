import unittest

from protocolo09.config import ErroConfig, montar

TCP = {"tipo": "tcp", "host": "127.0.0.1", "porta": 80}


def com(**servico):
    return {"servico": [{"nome": "web", "checagem": TCP, **servico}]}


class TesteConfig(unittest.TestCase):
    def recusa(self, dados, trecho):
        with self.assertRaisesRegex(ErroConfig, trecho):
            montar(dados)

    def test_padroes_sao_conservadores(self):
        config = montar(com(acao={"comando": ["true"]}))
        self.assertEqual((config.confirmacoes, config.freio_geral), (3, 3))
        self.assertEqual(config.servicos[0].acao.tentativas, 2)

    def test_recusa_comando_em_texto(self):
        self.recusa(com(acao={"comando": "systemctl restart nginx"}), "lista")

    def test_recusa_campo_digitado_errado(self):
        self.recusa(com(acao={"comando": ["true"], "tentativa": 1}), "tentativa")
        self.recusa({"motor": {"confirmacao": 1}, **com()}, "confirmacao")

    def test_recusa_dependencia_inexistente_e_em_circulo(self):
        self.recusa(com(depende_de="nada"), "não existe")
        self.recusa({"servico": [
            {"nome": "a", "checagem": TCP, "depende_de": "b"},
            {"nome": "b", "checagem": TCP, "depende_de": "a"},
        ]}, "círculo")

    def test_recusa_nome_repetido_e_lista_vazia(self):
        self.recusa({"servico": [{"nome": "a", "checagem": TCP}] * 2}, "mesmo nome")
        self.recusa({}, "nenhum")

    def test_recusa_checagem_incompleta(self):
        self.recusa(com(checagem={"tipo": "http"}), "url")
        self.recusa(com(checagem={"tipo": "ssh"}), "não existe")

    def test_recusa_numero_invalido(self):
        self.recusa({"motor": {"confirmacoes": 0}, **com()}, "confirmacoes")
        self.recusa({"motor": {"intervalo": True}, **com()}, "intervalo")


if __name__ == "__main__":
    unittest.main()
