# Tema 2.1 — Cloud Gaming e contenção de recursos

Desenho completo do tema escolhido. Este é o documento de referência do
experimento; `config/experimento.yaml` é a sua forma executável.

## Arquitetura do ambiente experimental

```
                    partição de CPU do experimento (núcleos de desempenho)
   ┌───────────────────────────────────────────────────────────────────────┐
   │                                                                       │
   │   ┌─────────────────────────┐          ┌───────────────────────────┐  │
   │   │  cgserver               │          │  carga concorrente        │  │
   │   │  laço de quadro a 60 Hz │          │  N processos CPU-bound    │  │
   │   │  render → encode → UDP  │          │  stress-ng ou laço puro   │  │
   │   └───────────┬─────────────┘          └───────────────────────────┘  │
   │               │ um pacote por quadro                                  │
   │               ▼                                                       │
   │   ┌─────────────────────────┐                                         │
   │   │  cgclient               │   mede latência de entrega e perdas     │
   │   └─────────────────────────┘                                         │
   └───────────────────────────────────────────────────────────────────────┘
                    ▲                          ▲
                    │                          │
        ┌───────────┴──────────┐   ┌────────────┴───────────┐
        │  amostrador          │   │  mecanismo de          │
        │  /proc/stat          │   │  mitigação aplicado    │
        │  /proc/pressure/*    │   │  taskset, cpu.max,     │
        │  /proc/<pid>/*       │   │  cpu.weight, nice, RT  │
        │  cgroup cpu.stat     │   └────────────────────────┘
        └──────────────────────┘
```

O driver `scripts/executar_experimento.sh` orquestra tudo: sobe a carga, sobe o
cliente, lança o servidor com o prefixo de mitigação, liga o amostrador,
espera, derruba tudo e grava os metadados da execução.

## Por que um servidor sintético

A alternativa seria usar um sistema real de Cloud Gaming, como Sunshine com
Moonlight. Duas razões pesaram contra.

A primeira é controle. O experimento precisa que o custo de CPU por quadro seja
uma variável de controle conhecida. Em um renderizador real esse custo varia com
o conteúdo da cena, e a variação apareceria na medida sem que se soubesse
distingui-la do efeito da contenção.

A segunda é a GPU. Em uma máquina virtual não há aceleração gráfica disponível, e
o renderizador cairia em rasterização por software, que é uma carga de CPU
disfarçada de carga de GPU. O modelo sintético é mais honesto: assume desde o
início que se está medindo um servidor com codificação por software.

O risco dessa escolha é o resultado ser artefato do modelo. A variante com
`ffmpeg` (`scripts/workload/executar_ffmpeg.sh`) existe para responder a isso,
rodando codificação H.264 real sob a mesma perturbação.

## Fatores e níveis

| Fator | Níveis | Justificativa |
|---|---|---|
| contenção | 0, 2, 4, 8 processos | 0 é o baseline; 8 é o dobro dos núcleos da partição, ou seja, sobrecarga de 2× |
| mitigação | nenhuma, afinidade, isolamento, cpu_max, cpu_weight, prioridade | cobre os quatro mecanismos citados no roteiro mais afinidade e prioridade |

Combinações com contenção 0 só existem com mitigação `nenhuma`: sem carga
concorrente não há o que mitigar. Isso reduz de 24 para 19 configurações.

## As mitigações, e o que cada uma testa

| Perfil | Mecanismo | Pergunta que responde |
|---|---|---|
| `afinidade` | `sched_setaffinity` no servidor | fixar sem isolar já ajuda? separa o efeito de parar de migrar do de parar de competir |
| `isolamento` | conjuntos de CPU disjuntos | eliminar a disputa recupera o baseline? |
| `cpu_max` | cgroup v2 `cpu.max` na carga | limitar a banda da carga basta? a que custo de vazão dela? |
| `cpu_weight` | cgroup v2 `cpu.weight` nos dois | reponderar sem reservar é suficiente para a cauda? |
| `prioridade` | `nice` na carga, `SCHED_FIFO` no servidor | a política de escalonamento resolve sem particionar? |

A hipótese H2 prevê que `isolamento` supere `cpu_weight` no p99, porque um
elimina a disputa e o outro apenas altera a proporção do compartilhamento sem
impedir preempção.

## Métricas

Ver `docs/metodologia.md`, seção de métricas. A métrica que sustenta a explicação
é o tempo de espera na fila de execução, lido por quadro de
`/proc/<pid>/schedstat`.

## Procedimento

1. `make verificar` recusa a coleta se o ambiente não estiver apto.
2. `sudo -E scripts/env/fixar_host.sh` fixa governador, turbo e schedstats.
3. O driver expande o plano, sorteia a ordem e grava o manifesto inicial.
4. Para cada execução: resfriamento, espera por temperatura, sobe carga, sobe
   cliente, lança servidor com o prefixo de mitigação, confere que a mitigação
   pegou, amostra, encerra, grava metadados.
5. Manifesto final e comparação com o inicial.
6. `make analisar` gera figuras, tabelas e relatório.
7. `sudo -E scripts/env/restaurar_host.sh`.

## Custo de execução

| Desenho | Configurações | Execuções | Duração estimada |
|---|---:|---:|---:|
| `config/piloto.yaml` | 4 | 12 | cerca de 5 min |
| `config/experimento.yaml` | 19 | 190 | cerca de 5 h |

Confira antes de começar com `make plano`. A coleta definitiva convém rodar
durante a noite, com a máquina sem uso interativo.

## Como ajustar se o efeito vier fraco

Se a diferença entre baseline e perturbação for pequena no piloto, a perturbação
não está atingindo o servidor. Em ordem de eficácia:

1. Aumentar `fatores.contencao` para além do número de núcleos da partição.
2. Reduzir `recursos.particao_cpus`, que concentra a disputa.
3. Aumentar `workload.trabalho_ms`, que reduz a folga do orçamento de quadro e
   torna o servidor mais sensível a qualquer espera.

O caminho oposto vale se o efeito vier saturado, com todos os prazos perdidos em
todas as configurações: nesse caso não há gradiente para comparar mitigações.
