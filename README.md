# Protocolo 09

Motor pequeno de recuperação de serviços. Ele confirma a falha, decide se pode agir, executa a correção com limite e só registra "recuperado" depois de checar o serviço de novo.

Python 3.11 ou mais novo, sem dependências externas.

[Decisões de projeto](docs/decisoes.md) · [Painel que lê este motor](https://github.com/Kaleb-Nunes/kns-noc-dashboard) · [Histórico](CHANGELOG.md)

## Rodando de verdade

Laboratório com Zabbix 7.0 e três sites em contêiner. Os contêineres foram derrubados com `docker stop`:

```text
$ python3 -m protocolo09 vigiar --agir exemplos/laboratorio-zabbix.toml
3 serviços, modo agir
13:32:08  loja            FALHA confirmada em 2 checagens: problema aberto no Zabbix: HTTP não responde
13:32:08  loja            agindo: docker start lab-loja
13:32:09  loja            comando terminou com código 0
13:32:21  loja            RECUPERADO por protocolo09, 17.3 s fora
13:32:51  estoque         FALHA confirmada em 2 checagens: http://127.0.0.1:18082/: Connection refused
13:32:51  estoque         agindo: docker start lab-estoque
13:32:51  estoque         comando terminou com código 0
13:32:53  estoque         RECUPERADO por protocolo09, 7.2 s fora
13:33:21  loja            FALHA confirmada em 2 checagens: problema aberto no Zabbix: HTTP não responde
13:33:21  loja            agindo: docker start lab-loja
13:33:21  loja            comando terminou com código 0
13:33:33  loja            RECUPERADO por protocolo09, 17.2 s fora
13:34:08  loja            FALHA confirmada em 2 checagens: problema aberto no Zabbix: HTTP não responde
13:34:08  loja            ESCALADO para uma pessoa: já agiu 2x em 60 min
```

A loja é vigiada pelo Zabbix. Na terceira queda dentro de uma hora o motor parou de religar e chamou uma pessoa, porque serviço que cai toda hora tem uma causa que o reinício esconde.

Para repetir, suba o [laboratório do painel](https://github.com/Kaleb-Nunes/kns-noc-dashboard#laboratório-com-zabbix-de-verdade) e exporte o `ZABBIX_TOKEN` que ele grava no `.env`.

## Como ele decide

```mermaid
flowchart LR
    A[Checar] --> B[Confirmar<br>3 falhas seguidas]
    B --> C{Pode agir?}
    C -- sim --> D[Corrigir]
    D --> E[Checar<br>de novo]
    E --> F[Registrar]
    C -- não --> F
```

A parte difícil é saber quando ficar parado:

| Situação | O que o motor faz |
| --- | --- |
| Não deu para checar (DNS, API ou token) | Registra "sem dado" e não conta como queda |
| O serviço de que ele depende também caiu | Marca como consequência e espera a causa voltar |
| 3 falhas independentes ao mesmo tempo | Freio geral: o problema deve ser a rede ou a própria máquina |
| Já agiu 2 vezes na última hora | Chama uma pessoa, mesmo que as ações tenham funcionado |
| Está sem `--agir` | Registra o comando que rodaria |

Os motivos e o custo de cada regra estão em [decisões de projeto](docs/decisoes.md).

## Testar em um minuto

```bash
git clone https://github.com/Kaleb-Nunes/protocolo-09-core
cd protocolo-09-core
python3 laboratorio/demonstrar.py
```

O laboratório sobe três serviços HTTP na sua máquina, mata os processos e deixa o motor trabalhar. São três cenas: modo observar, correção liberada e queda em cadeia, em que o site espera o gateway voltar.

## Usar

```bash
cp exemplos/exemplo.toml servicos.toml
python3 -m protocolo09 conferir servicos.toml        # valida e checa uma vez, sem agir
python3 -m protocolo09 vigiar servicos.toml          # observa e registra o que faria
python3 -m protocolo09 vigiar servicos.toml --agir   # executa as correções
python3 -m protocolo09 auditoria auditoria.jsonl     # confere o log e resume os incidentes
```

Um serviço no arquivo fica assim:

```toml
[[servico]]
nome = "site"
depende_de = "roteador"
checagem = { tipo = "http", url = "http://127.0.0.1/", contem = "Entrar" }

[servico.acao]
comando = ["systemctl", "restart", "nginx"]
tentativas = 2
janela = 3600
espera = 5
```

| Checagem | O que confere | Vira "sem dado" quando |
| --- | --- | --- |
| `tcp` | A porta aceita conexão | O nome não resolve no DNS |
| `http` | Status e, se quiser, um texto da página | O nome não resolve no DNS |
| `zabbix` | Existe problema aberto para o host | A API não responde, o token é recusado ou o host não existe |

O token do Zabbix vem da variável `ZABBIX_TOKEN`. Use um usuário que só leia `host.get` e `problem.get`.

## Testes

```bash
python3 -m unittest
```

São 38 testes. A lógica de decisão roda com relógio falso. Rede, processo, encerramento de comando travado e o ciclo completo rodam com socket e processo reais. Passam no Linux com Python 3.11, 3.12 e 3.13.

## Limites

- Nunca rodou em produção. O que existe é laboratório.
- Não configura equipamento de rede. A correção é um comando local, executado com a permissão do usuário que roda o motor. Crie um usuário só para isso.
- O tempo fora conta da primeira checagem que falhou. A queda real começou até um intervalo antes, mais o tempo de detecção do Zabbix quando ele é a fonte.
- As correções rodam uma de cada vez. Uma ação lenta atrasa a rodada seguinte.
- O motor não vigia a si mesmo. Monitore a idade do `estado.json` por fora.
- Testado só com Zabbix 7.0. No Windows não foi testado.

## Autor

Kaleb Nunes, analista de suporte e infraestrutura. [LinkedIn](https://linkedin.com/in/kalebnunes)

Código escrito com apoio de IA. Licença [MIT](LICENSE).
