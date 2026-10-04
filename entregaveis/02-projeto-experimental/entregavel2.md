<!-- Gerado por analysis/gerar_entregavel2.py. Não editar números à mão. -->
# 2º Entregável — Projeto Experimental

## Contenção de CPU em servidores de Cloud Gaming: impacto na latência de quadro e mitigação por isolamento no Linux

**Integrantes:** Alan Clemente Vieira Borba de Paiva Figueiredo Santos
(202514320027); Thalyson Felicio (202514320009); Carlos Gabriel (202514320024).

### 1. Arquitetura do ambiente experimental

![Arquitetura planejada](../../article/figuras/arquitetura.png)

O experimento será executado em uma VM VirtualBox. Dentro dela, servidor e
carga disputam a partição de CPUs virtuais; cliente, driver e coletores ficam
fora dessa partição. No perfil de isolamento, servidor e carga recebem
subconjuntos disjuntos. Frequência, turbo, temperatura e afinidade da VM são
controlados ou registrados no hospedeiro.

### 2. Hardware e software

| Item | Planejamento |
|---|---|
| Hospedeiro | Intel Core i5-13450HX, 10 núcleos e 16 threads; 16 GiB; Fedora 43 Workstation |
| Hipervisor | VirtualBox 7.2.14 |
| VM | 6 vCPUs, 4 GiB, 20 GiB, Fedora Server 43, sem interface gráfica |
| Partição | vCPUs 0,1,2,3; instrumentação nas vCPUs 4,5 |
| Software | Linux, cgroup v2, gcc, Python, stress-ng e scripts do projeto; versões registradas em manifesto |

### 3. Fatores e configurações que serão comparados

| Fator | Níveis |
|---|---|
| Contenção | 0, 2, 4, 8 processos concorrentes |
| Mitigação | sem mitigação, afinidade de CPU, particionamento, cota (cpu.max), peso (cpu.weight), prioridade (nice/SCHED_FIFO) |

Contenção zero ocorre somente sem mitigação. O desenho contém
**19 configurações** e segue *baseline → perturbação → mitigação*.

### 4. Workloads

O servidor sintético em C executa renderização e codificação determinísticas,
envia um pacote UDP por quadro e segue prazos absolutos a 60 fps
(16,7 ms). O custo alvo é calibrado uma vez sem concorrência e as
mesmas iterações são usadas em toda a rodada. Quadros atrasados avançam até o
próximo período futuro, contabilizando descartes.

A perturbação usa um processo `stress-ng --matrixprod` por unidade de
contenção, confinado à partição. O servidor sintético controla o custo de CPU e
evita depender de GPU dentro da VM.

### 5. Métricas

| Métrica | Papel e origem |
|---|---|
| Latência de quadro (principal) | liberação até fim da codificação/envio; relógio monotônico e folga |
| Tempo de quadro e FPS efetivo | ritmo de entrega e descartes |
| Prazos perdidos | fração cuja latência supera o período |
| Espera na fila e preempções | `/proc/<pid>/schedstat` e `getrusage` |
| Pressão e estrangulamento | PSI e `cpu.stat` |

Serão analisados média, mediana, p95 e p99 da latência por repetição.

### 6. Ferramentas de medição

O `cgserver` usa `clock_gettime`, `schedstat`, `getrusage` e `sched_getcpu`.
O cliente UDP registra entregas e perdas. A cada 0.2 s,
o amostrador lê `/proc/stat`, `/proc/pressure/*`, métricas do processo e do
cgroup. Manifestos registram hardware, kernel, virtualização e versões.

### 7. Quantidade de repetições

Serão feitas **10 repetições por configuração**, totalizando
**190 execuções**. Isso permite estimar a variabilidade entre
execuções e realizar comparações não paramétricas, mantendo a rodada executável
em uma noite. A ordem será sorteada com semente 20262 e o aquecimento
de 10 s será descartado.

### 8. Procedimento experimental

1. Preparar o hospedeiro, restringir a VM e verificar o convidado.
2. Gravar o manifesto inicial e calibrar o servidor sem carga.
3. Expandir e sortear o plano.
4. Para cada execução: resfriar por 20 s; iniciar carga,
   cliente, servidor e coletores; conferir a mitigação; descartar o aquecimento;
   medir por 60 s; encerrar e gravar metadados.
5. Repetir execuções inválidas, gravar o manifesto final, analisar os dados e
   restaurar o hospedeiro.

A duração estimada é **294,5 minutos**. A versão introdutória do
artigo, com Introdução, Fundamentação Teórica e Metodologia Experimental, está
no projeto Overleaf `20262_cbes_so_grupo9_tema_2_1_Carlos_Alan_Thalyson`.
