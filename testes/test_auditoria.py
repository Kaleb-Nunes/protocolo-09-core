import json
import tempfile
import unittest
from pathlib import Path

from protocolo09.auditoria import Auditoria, CorrenteQuebrada, EmUso, incidentes, ler


class TesteAuditoria(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.arquivo = Path(pasta.name) / "auditoria.jsonl"
        registro = Auditoria(self.arquivo)
        registro.registrar("falha_confirmada", "web", 100.0, desde=90.0)
        registro.registrar("acao_iniciada", "web", 101.0, comando=["reiniciar"])
        registro.registrar("recuperado", "web", 110.0, por="protocolo09", fora_s=20.0)
        registro.fechar()

    def quebrar(self, mudar):
        linhas = self.arquivo.read_text(encoding="utf-8").splitlines()
        self.arquivo.write_text("\n".join(mudar(linhas)) + "\n", encoding="utf-8")

    def test_arquivo_integro(self):
        self.assertEqual([r["seq"] for r in ler(self.arquivo)], [1, 2, 3])

    def test_percebe_linha_editada(self):
        self.quebrar(lambda l: [l[0], l[1].replace("reiniciar", "nada"), l[2]])
        with self.assertRaisesRegex(CorrenteQuebrada, "linha 2"):
            list(ler(self.arquivo))

    def test_percebe_linha_apagada_no_meio(self):
        self.quebrar(lambda l: [l[0], l[2]])
        with self.assertRaisesRegex(CorrenteQuebrada, "linha 2"):
            list(ler(self.arquivo))

    def test_nao_continua_em_cima_de_arquivo_alterado(self):
        self.quebrar(lambda l: [l[0].replace("web", "erp"), *l[1:]])
        with self.assertRaises(CorrenteQuebrada):
            Auditoria(self.arquivo)

    def test_continua_a_corrente_ao_reabrir(self):
        registro = Auditoria(self.arquivo)
        novo = registro.registrar("sem_dado", "web", 120.0)
        registro.fechar()
        self.assertEqual(novo["seq"], 4)
        self.assertEqual(len(list(ler(self.arquivo))), 4)

    def test_dois_motores_no_mesmo_arquivo(self):
        primeiro = Auditoria(self.arquivo)
        self.addCleanup(primeiro.fechar)
        with self.assertRaises(EmUso):
            Auditoria(self.arquivo)

    def test_incidente_aberto_e_consequencia(self):
        lista = incidentes([
            {"evento": "falha_confirmada", "servico": "link", "desde": 1.0},
            {"evento": "falha_confirmada", "servico": "web", "desde": 2.0},
            {"evento": "suprimido", "servico": "web", "causa": "link"},
            {"evento": "recuperado", "servico": "web", "em": 9.0, "por": "externo"},
        ])
        self.assertEqual([(i.servico, i.fim, i.causa) for i in lista],
                         [("link", None, None), ("web", 9.0, "link")])

    def test_uma_linha_e_um_json(self):
        for linha in self.arquivo.read_text(encoding="utf-8").splitlines():
            self.assertIn("hash", json.loads(linha))


if __name__ == "__main__":
    unittest.main()
