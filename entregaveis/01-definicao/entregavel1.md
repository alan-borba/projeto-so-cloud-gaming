# 1º Entregável — Definição do Projeto

> Rascunho pronto para revisão na call. O que falta está marcado com `⟨…⟩`.
> Alternativas de questão de pesquisa e hipótese estão em
> [`opcoes-rq-hipotese.md`](opcoes-rq-hipotese.md), para escolher em vez de
> redigir do zero.

---

## Título provisório

**Contenção de recursos em servidores de Cloud Gaming: medindo o efeito do
escalonador de CPU sobre a latência de quadro e avaliando mecanismos de
isolamento do Linux**

## Integrantes

| Nome | Matrícula | E-mail |
|---|---|---|
| ⟨integrante 1⟩ | ⟨matrícula⟩ | ⟨e-mail⟩ |
| ⟨integrante 2⟩ | ⟨matrícula⟩ | ⟨e-mail⟩ |
| ⟨integrante 3⟩ | ⟨matrícula⟩ | ⟨e-mail⟩ |

## Problema investigado

Em uma sessão de Cloud Gaming o jogo executa em um servidor remoto que renderiza,
codifica e transmite cada quadro ao jogador. A qualidade percebida não depende da
média de quadros produzidos, e sim de cada quadro chegar dentro do prazo: a 60
quadros por segundo, o orçamento é de aproximadamente 16,7 ms, e um único quadro
atrasado aparece como um engasgo.

Por razões de custo, provedores consolidam várias sessões e outras cargas em um
mesmo hospedeiro. Isso coloca o servidor de jogo, que tem requisito temporal
rígido, em disputa por CPU com processos que não têm requisito algum. O problema
investigado é o efeito dessa disputa sobre a **distribuição** do tempo de quadro,
e não apenas sobre a sua média, e quais mecanismos do Sistema Operacional
conseguem restaurar o comportamento original.

## Motivação

Três razões sustentam a escolha do tema.

A primeira é prática. Consolidar cargas é o que torna o serviço economicamente
viável, mas consolidar demais destrói exatamente a propriedade que o serviço
vende. Saber quanto se pode consolidar antes de a experiência degradar é uma
decisão de operação real.

A segunda é metodológica. A degradação de uma aplicação sensível a prazo aparece
primeiro na cauda da distribuição, enquanto a média permanece praticamente
intacta. Um trabalho que olhasse só para a média concluiria, erradamente, que não
há problema. O tema obriga a usar percentis, distribuições e intervalos de
confiança, que é o instrumental que a disciplina pede.

A terceira é que a causa é diretamente mensurável. O Linux expõe, por processo, o
tempo que a tarefa passou pronta esperando na fila de execução do escalonador
(`/proc/<pid>/schedstat`) e o número de preempções involuntárias que sofreu
(`getrusage`). Isso permite ir além de constatar que uma configuração é mais
lenta: permite mostrar **por qual mecanismo** ela ficou mais lenta.

## Questão de pesquisa

**RQ1** — Qual é o impacto da contenção de CPU gerada por aplicações concorrentes
sobre a latência de quadro de um servidor de Cloud Gaming, em particular sobre os
percentis p95 e p99?

**RQ2** — Em que medida os mecanismos de isolamento de CPU do Linux (afinidade,
particionamento de CPU, `cpu.max`, `cpu.weight` e prioridade de escalonamento)
recuperam o desempenho perdido, e a que custo?

**RQ3** — Qual mecanismo do Sistema Operacional explica quantitativamente a
degradação observada?

## Hipótese

**H1** — A contenção de CPU degrada os percentis altos do tempo de quadro de
forma desproporcional em relação à média.

**H2** — O particionamento de CPU reduz o p99 mais do que a reponderação por
`cpu.weight`, porque elimina a disputa na fila de execução em vez de apenas
alterar a proporção de tempo concedida a cada processo.

**H3** — O tempo de espera na fila de execução do escalonador, medido por
processo, explica a variação observada nos percentis altos do tempo de quadro.

## Sistema ou aplicação que será avaliado

Um **servidor de Cloud Gaming instrumentado**, implementado em C, que reproduz a
estrutura temporal de um laço de jogo: a cada período executa uma etapa de
renderização e uma de codificação, com custo de CPU calibrado em tempo de
execução, envia o quadro por UDP a um cliente e dorme até o próximo prazo
absoluto. Para cada quadro registra o tempo de quadro, a folga em relação ao
prazo, o tempo de espera na fila de execução, as preempções involuntárias e a CPU
em que o quadro terminou.

Modelar o custo do quadro, em vez de renderizar de fato, dá controle sobre a
variável mais importante do desenho, que é quanto de CPU cada quadro consome. Como
verificação externa, o mesmo desenho será aplicado a uma variante com codificação
H.264 real em baixa latência sobre fonte de vídeo sintética, para confirmar que o
efeito não é artefato do modelo.

A perturbação é gerada por processos concorrentes intensivos em CPU, em número
controlado, no mesmo conjunto de núcleos.

## Mecanismo de Sistema Operacional envolvido

**Escalonamento de CPU e isolamento de recursos.** Especificamente:

| Mecanismo | Interface | Papel no experimento |
|---|---|---|
| Fila de execução do escalonador | `/proc/<pid>/schedstat` | métrica que explica a degradação |
| Preempção involuntária | `getrusage` | evidência de disputa |
| Afinidade de CPU | `sched_setaffinity` | mitigação |
| Particionamento de CPU | conjuntos disjuntos | mitigação |
| Cota de banda de CPU | cgroup v2 `cpu.max` | mitigação |
| Peso no escalonador | cgroup v2 `cpu.weight` | mitigação |
| Política de escalonamento | `nice`, `SCHED_FIFO` | mitigação |
| Saturação do hospedeiro | PSI, `/proc/pressure/cpu` | confirmação do lado do sistema |

## Encadeamento experimental

```
servidor sozinho      →   servidor + carga concorrente   →   servidor + carga + isolamento
   (baseline)                   (perturbação)                       (mitigação)
```

## Evidência preliminar

⟨Manter ou remover conforme a orientação do professor para este entregável.⟩

O ambiente experimental já está implementado e uma execução piloto foi realizada,
com três repetições por configuração e janelas de 15 s. Os resultados preliminares
sustentam a direção das hipóteses:

| Configuração | Média (ms) | p99 (ms) | Prazos perdidos | Espera na runqueue |
|---|---:|---:|---:|---:|
| Baseline, sem carga | 16,67 | 16,78 | 0,0 % | 0,01 ms/quadro |
| 4 concorrentes, sem mitigação | 16,68 | 20,58 | 32,1 % | 5,07 ms/quadro |
| 4 concorrentes, particionamento | 16,67 | 16,78 | 0,3 % | 0,05 ms/quadro |

A média praticamente não se move enquanto quase um terço dos quadros perde o
prazo, o que é exatamente o comportamento que H1 prevê. A espera na fila de
execução varia por um fator de aproximadamente 400 entre baseline e perturbação, e
volta ao patamar original sob isolamento, o que sustenta H3.
