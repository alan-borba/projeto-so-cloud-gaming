# 1º Entregável — Definição do Projeto

> Entregue em 09/09/2026 e aprovado integralmente pelo professor.

## Contenção de CPU em servidores de Cloud Gaming: impacto na latência de quadro e mitigação por isolamento no Linux

**Integrantes:** Alan Clemente Vieira Borba de Paiva Figueiredo Santos
(202514320027, alan.borba@academico.ifpb.edu.br); Thalyson Felicio
(202514320009, thalyson.felicio@academico.ifpb.edu.br); Carlos Gabriel
(202514320024, carlos.rodrigues.1@academico.ifpb.edu.br).

### Problema investigado

Em uma sessão de *Cloud Gaming*, o jogo executa em um servidor remoto que
renderiza, codifica e transmite quadros ao jogador. Como a experiência depende
de cada quadro chegar no prazo, uma aplicação desse tipo sofre mais com atrasos
de cauda do que com pequenas mudanças na média. O problema investigado é como a
disputa por CPU com aplicações concorrentes degrada a latência de quadro,
especialmente os percentis p95 e p99, e quais mecanismos do Sistema Operacional
conseguem reduzir essa degradação.

### Motivação

Provedores de *Cloud Gaming* precisam consolidar várias sessões e outras cargas
no mesmo hospedeiro para reduzir custo, mas essa consolidação pode prejudicar
justamente a baixa latência vendida pelo serviço. O tema é adequado para a
disciplina porque liga um fenômeno percebido pelo usuário, os engasgos de
quadro, a mecanismos internos do sistema, como fila de execução do escalonador,
preempções e controle de CPU por *cgroups*. Além disso, obriga a analisar
distribuições e percentis, não apenas médias.

### Questão de pesquisa

Qual é o impacto da contenção de CPU gerada por aplicações concorrentes sobre a
latência de quadro de um servidor de *Cloud Gaming*, e em que medida mecanismos
de isolamento de CPU do Linux recuperam o desempenho perdido?

### Hipótese

A contenção de CPU degrada os percentis altos do tempo de quadro de forma
desproporcional em relação à média. Espera-se que o
particionamento/isolamento de CPU reduza melhor o p99 do que mecanismos apenas
proporcionais, como `cpu.weight`, porque diminui a espera do servidor na fila de
execução.

### Sistema ou aplicação avaliado

Será avaliado um servidor de *Cloud Gaming* instrumentado, implementado em C,
que simula o laço temporal de um jogo: renderização, codificação, envio do
quadro por UDP e espera até o próximo prazo absoluto. Para cada quadro, o
servidor registra tempo de quadro, folga ou atraso em relação ao prazo, CPU
utilizada, preempções involuntárias e tempo de espera na fila do escalonador. A
perturbação será gerada por processos concorrentes intensivos em CPU executando
no mesmo hospedeiro.

### Mecanismo de Sistema Operacional envolvido

O mecanismo central é o escalonamento de CPU no Linux, observado pela espera na
fila de execução e pelas preempções involuntárias. Como mecanismos de
mitigação, serão avaliados afinidade de CPU, particionamento de núcleos,
prioridade de escalonamento e controles de *cgroup* v2, como `cpu.max` e
`cpu.weight`. O experimento seguirá o encadeamento: servidor sozinho, servidor
com carga concorrente e servidor com carga concorrente sob isolamento.
