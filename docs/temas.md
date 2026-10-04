# Os dez temas do roteiro, avaliados contra esta máquina

Documento de rede de segurança. O grupo escolheu o tema 2.1, e é ele que está
implementado. Esta tabela existe para o caso de o recorte mudar, e para justificar
a escolha no artigo e na apresentação.

A avaliação considera a máquina descrita em `docs/ambiente.md`: notebook com
processador híbrido, 16 GiB de memória, zram ativo, disco quase cheio, cgroup v2
com `cpu`, `io`, `memory` e `pids` delegados, mas **sem** `cpuset`.

| Tema | Viabilidade | O que exige | Risco principal |
|---|---|---|---|
| **2.1 Cloud Gaming e contenção** | **alta, escolhido** | apenas CPU e cgroup, tudo já delegado | perturbação fraca se a partição for grande demais |
| 2.2 Noisy neighbor em containers | alta | Docker ou Podman, já instalados | muito próximo do 2.1; o disco cheio limita imagens |
| 2.3 Consolidação de VMs | baixa | várias VMs simultâneas | 3,6 GiB livres não comportam; 16 GiB de RAM limitam a poucas VMs |
| 2.4 Pressão de memória | média | limitar `memory.max`, medir page faults | zram já ocupado distorce o baseline; risco de travar a máquina |
| 2.5 zram e swap | média | alternar entre sem swap, swap em disco e zram | exige mexer no swap do sistema em uso; requer root e reinicializações |
| 2.6 Transparent Huge Pages | média | alternar THP entre always, madvise e never | efeito costuma ser pequeno e exige carga bem escolhida; `perf` para TLB misses precisa de sysctl |
| 2.7 Isolamento de E/S | média | `fio`, controlador `io` do cgroup | btrfs com cópia-na-escrita e compressão confunde a medida; disco quase cheio degrada a linha de base |
| 2.8 Cold start | alta | vários runtimes instalados, medir tempo de início | pouco ligado a mecanismo de SO se ficar só em cronometrar; precisa medir page cache e carregamento de bibliotecas |
| 2.9 Comunicação entre processos | alta | apenas sockets e memória compartilhada | risco de virar comparação de números sem explicar mecanismo |
| 2.10 Overhead de monitoramento | média | `perf`, eBPF, `bpftrace` | exige privilégio; e é um tema que naturalmente vira subseção de outro |

## Por que o tema 2.1 é a escolha certa aqui

**Não depende de nada que a máquina não tenha.** Os controladores `cpu` já estão
delegados ao usuário e `taskset` funciona sem privilégio, então o experimento
inteiro roda sem root. Comparado ao tema 2.3, que precisaria de espaço em disco
inexistente, ou ao 2.7, que esbarra no comportamento do btrfs, é o de menor risco
de infraestrutura.

**Tem o encadeamento pronto.** Baseline, perturbação e mitigação saem
naturalmente do problema, e o roteiro cita justamente afinidade, cgroups,
prioridades e isolamento de CPU como técnicas possíveis, e FPS, frame time,
latência, p95, p99, trocas de contexto e PSI como métricas.

**A explicação é mensurável.** O tempo de espera na fila de execução liga a causa
ao efeito de forma direta e quantitativa. Vários dos outros temas exigiriam
inferir o mecanismo em vez de medi-lo.

**O piloto confirmou.** Com quatro processos concorrentes, a média do tempo de
quadro praticamente não se moveu enquanto 32 % dos quadros perderam o prazo e a
espera na fila de execução subiu por um fator próximo de 400. O efeito existe, é
grande e é explicável.

## Se o grupo quiser mudar de recorte

Os temas 2.2, 2.9 e 2.10 reaproveitam a maior parte da infraestrutura já pronta:
o driver, o amostrador, a biblioteca de isolamento e a análise inteira são
independentes de tema. O que mudaria é o programa de carga em
`scripts/workload/` e os fatores em `config/experimento.yaml`.

Os temas 2.4, 2.5 e 2.6 exigiriam trocar as métricas de CPU por métricas de
memória no amostrador, o que é uma alteração localizada em
`scripts/collect/amostrador.sh`.
