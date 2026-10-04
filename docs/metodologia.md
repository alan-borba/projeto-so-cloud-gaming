# Metodologia experimental

Guia de referência para o grupo. Explica os termos que o roteiro exige e como
cada um aparece neste projeto, para que ninguém precise redescobrir a razão de
uma decisão no meio da escrita do artigo.

## As variáveis

**Variável independente** é o que se manipula de propósito. Aqui são duas: o
nível de contenção, ou seja, quantos processos concorrentes disputam CPU; e a
estratégia de mitigação aplicada. Ambas estão em `config/experimento.yaml`, na
seção `fatores`.

**Variável dependente** é o que se mede. A principal é a latência de quadro
(da liberação nominal ao fim do trabalho), com seus percentis. Ao lado dela
vêm o tempo de quadro entre entregas, a taxa de prazos perdidos e o tempo de espera na
fila de execução, as preempções involuntárias e a latência de entrega ao cliente.

**Variável de controle** é o que se mantém constante para não contaminar a
comparação. Neste projeto: a partição de CPU, o custo de CPU por quadro, a taxa
de quadros alvo, o tamanho do conjunto de trabalho da renderização, o governador
de frequência, o estado do turbo, a duração da medição e o período de
aquecimento.

Um erro comum é confundir controle com mitigação. A partição de CPU é variável de
controle, não mitigação: ela vale igualmente para todas as configurações,
inclusive a que não aplica isolamento nenhum. O que muda entre configurações é
apenas o mecanismo aplicado dentro da partição.

## O encadeamento exigido

```
baseline  →  perturbação  →  mitigação
```

O roteiro é explícito: o trabalho não pode se limitar a comparar duas
configurações e dizer qual é mais rápida. Cada mitigação é comparada com a mesma
carga sem mitigação alguma, e ambas com o baseline sem carga. Sem os três pontos
não se sabe se a mitigação recuperou o desempenho ou apenas melhorou um pouco um
cenário já degradado.

## Repetições e aleatorização

Uma execução única não distingue efeito de acaso. O desenho usa múltiplas
repetições por configuração, definidas em `repeticoes`.

A ordem das execuções é sorteada com semente fixa. A razão é concreta: se todas
as repetições de uma configuração rodassem em sequência, a configuração executada
por último pegaria a máquina mais quente e apareceria pior, sem que isso tivesse
qualquer relação com o tratamento. O sorteio distribui a deriva entre as
configurações. A semente fixa mantém a ordem reproduzível, e o plano sorteado é
gravado em `plano.tsv` junto com os dados.

## Aquecimento

Os primeiros segundos de cada execução são marcados como aquecimento e descartados
na análise. Neles o processo ainda está estabilizando: caches frios, primeira
alocação de páginas, frequência subindo. Incluí-los misturaria transiente com
regime permanente.

## A unidade de análise

Este é o ponto estatístico mais fácil de errar. Uma execução de 60 s a 60 quadros
por segundo produz 3600 quadros. É tentador tratá-los como 3600 observações
independentes, mas eles não são: compartilham o mesmo processo, a mesma
temperatura, o mesmo sorteio de CPUs e a mesma calibração. Tratá-los como
independentes produziria intervalos de confiança absurdamente estreitos, um erro
conhecido como pseudo-replicamento.

A regra adotada é: **resumir primeiro por repetição, agregar depois entre
repetições**. Cada execução vira uma linha com média, mediana, p95 e p99; a
estatística entre configurações trabalha sobre essas linhas. Isso está
implementado em `estatistica.por_repeticao` e `estatistica.entre_repeticoes`.

## Intervalos de confiança

Os intervalos de 95 % vêm de bootstrap de percentis, e não da fórmula normal.
Duas razões: a distribuição da latência de quadro é assimétrica sob contenção, então
a aproximação normal subestimaria a incerteza justamente na cauda, que é o objeto
do estudo; e o p99 não tem fórmula fechada simples para intervalo, enquanto o
bootstrap funciona para qualquer estatística.

## Comparações e tamanho de efeito

As comparações usam o teste de Mann-Whitney, não o teste t, porque não se pode
supor normalidade. Junto com o p-valor vai o delta de Cliff, uma medida de
tamanho de efeito. A razão é prática: o p-valor não informa sozinho se a
diferença entre repetições independentes tem relevância prática. O tamanho de
efeito responde a essa segunda pergunta.

## Métricas coletadas

### Nível de aplicação, por quadro

| Métrica | Origem | O que revela |
|---|---|---|
| latência de quadro | período menos folga | liberação nominal até fim do trabalho |
| tempo de quadro | relógio monotônico no laço | ritmo entre entregas consecutivas |
| quadros descartados | lacunas na grade temporal | slots pulados após atraso |
| folga em relação ao prazo | prazo menos fim do trabalho | margem restante no orçamento |
| prazo perdido | folga negativa | engasgo visível |
| duração de render e encode | relógio por etapa | onde o tempo foi gasto |

### Nível de processo, por quadro

| Métrica | Origem | O que revela |
|---|---|---|
| espera na fila de execução | `/proc/<pid>/schedstat` | **a causa**: tempo pronto sem CPU |
| tempo em CPU | `/proc/<pid>/schedstat` | trabalho efetivamente executado |
| preempções involuntárias | `getrusage` | quantas vezes foi tirado da CPU |
| preempções voluntárias | `getrusage` | quantas vezes cedeu a CPU, uma por quadro em regime |
| CPU de término | `sched_getcpu` | migrações entre núcleos |

### Nível de cgroup

| Métrica | Origem | O que revela |
|---|---|---|
| uso de CPU | `cpu.stat` | consumo real do grupo |
| estrangulamentos | `cpu.stat` `nr_throttled` | quantas vezes a cota foi esgotada |
| tempo estrangulado | `cpu.stat` `throttled_usec` | quanto tempo o grupo ficou suspenso |
| pressão do grupo | `cpu.pressure` | saturação vista de dentro do grupo |

### Nível de sistema

| Métrica | Origem | O que revela |
|---|---|---|
| utilização por modo | `/proc/stat` | user, system, iowait, steal |
| trocas de contexto | `/proc/stat` | atividade do escalonador |
| pressão de CPU, E/S e memória | `/proc/pressure/*` | saturação do hospedeiro |
| temperatura e frequência | zona térmica, `scaling_cur_freq` | deriva do ambiente |

## A cadeia que o artigo precisa fechar

O critério central de avaliação da disciplina é a cadeia abaixo. Cada elo tem uma
métrica correspondente, e é isso que separa uma investigação de uma comparação.

```
problema real            sessão de jogo engasga quando o hospedeiro é compartilhado
      ↓
mecanismo do SO          o escalonador põe o servidor na fila de execução
      ↓
experimento controlado   contenção e mitigação como fatores, partição fixa
      ↓
métrica                  espera na runqueue, latência de quadro, prazos perdidos
      ↓
resultado                o p99 degrada muito mais que a média
      ↓
explicação               a espera acumulada no período consome a folga do orçamento
```

## Erros que este desenho evita de propósito

1. **Comparar médias.** A média esconde a cauda, que é justamente o que degrada.
2. **Uma execução por configuração.** Sem repetições não há como separar efeito
   de acaso.
3. **Ordem sequencial.** Confundiria deriva térmica com efeito do tratamento.
4. **Tratar quadros como independentes.** Produziria confiança falsa.
5. **Confiar que a mitigação foi aplicada.** `conferir_mitigacao` verifica com o
   processo já em execução; nesta máquina há um mecanismo que falha em silêncio.
6. **Ambiente não registrado.** Cada rodada grava um manifesto antes e outro
   depois, e a diferença é inspecionada.
