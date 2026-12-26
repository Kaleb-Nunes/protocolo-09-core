# Decisões

Cada item diz o que foi escolhido, por quê e o que isso custa.

## 1. Três respostas para uma checagem

A checagem devolve "respondeu", "falhou" ou "sem dado". Se o Zabbix não responde, se o token venceu ou se o nome não resolve no DNS, o motor não sabe o estado do serviço. Tratar isso como queda faria o motor reiniciar um serviço saudável por um problema em outro lugar.

Custo: durante uma falha de DNS, o motor fica parado. O registro mostra "sem dado", e alguém precisa olhar.

## 2. O padrão é observar

Sem `--agir`, o motor registra o comando que rodaria e não executa nada. Dá para deixar dias em observação e ler o log antes de liberar.

Custo: quem esquece o `--agir` acha que está protegido. Por isso o modo aparece na primeira linha da saída e em `estado.json`.

## 3. Comando que terminou bem não prova que o serviço voltou

`systemctl restart` pode sair com código 0 e o serviço morrer dois segundos depois. O motor espera o tempo configurado e repete a checagem. Só então registra a recuperação.

Custo: cada correção demora mais, pelo menos o valor de `espera`.

## 4. Limite de ações por janela, contando as que deram certo

Um serviço que cai e volta quatro vezes por noite parece saudável de manhã. O motor age até o limite (2 por hora, por padrão) e depois chama uma pessoa, mesmo que as ações anteriores tenham funcionado. O limite é relido do log quando o motor reinicia.

Custo: depois do limite o serviço fica fora até alguém agir. Quem prefere o contrário aumenta `tentativas` sabendo o que está trocando.

## 5. Dependência e freio geral

Se o roteador caiu, reiniciar o site atrás dele não resolve. O motor marca o site como consequência e espera. Quando o roteador volta, o site ainda ganha algumas rodadas para voltar sozinho.

O freio geral cobre o que não foi cadastrado: com 3 falhas independentes ao mesmo tempo, o mais provável é que o problema seja a rede ou a própria máquina do motor. Nenhuma ação roda.

Custo: três serviços realmente quebrados ao mesmo tempo ficam esperando uma pessoa.

## 6. Comando em lista, sem shell

`["systemctl", "restart", "nginx"]` vai direto para o sistema. Não existe interpretação de `;`, `|` ou `$()`. Comando que passa do limite é encerrado com os processos filhos.

Custo: quem precisa de pipe escreve um script e chama o script.

## 7. Auditoria encadeada

Cada linha do log carrega o hash da anterior. `protocolo09 auditoria` acusa a primeira linha editada ou apagada no meio, e o motor se recusa a continuar em cima de um log alterado.

Custo e limite: cortar o fim do arquivo não quebra a corrente, e quem controla a máquina pode refazer o log inteiro. Para valer como prova, o log precisa ser copiado para outra máquina.
