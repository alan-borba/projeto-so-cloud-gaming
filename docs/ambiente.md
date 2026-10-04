# Ambiente de medição

Documento de leitura obrigatória antes de interpretar qualquer resultado. Ele
lista os fatores desta máquina que podem se confundir com o efeito do tratamento,
e o que foi feito a respeito de cada um. É também a fonte da seção de Ameaças à
Validação do artigo.

Os números abaixo foram atualizados em 4 de outubro de 2026. Os valores correntes de
cada rodada ficam em `data/raw/<run_id>/manifesto-inicial.json`, e é de lá que a
tabela de ambiente do artigo é gerada. **Não copie os números daqui para o
artigo**: use `make analisar`.

## A máquina

| Item | Valor |
|---|---|
| Processador | Intel Core i5-13450HX, 10 núcleos, 16 threads |
| Núcleos de desempenho | CPUs 0 a 11, 6 núcleos físicos, até 4,6 GHz |
| Núcleos de eficiência | CPUs 12 a 15, 4 núcleos, até 3,4 GHz |
| Memória | 16 GiB (15,3 GiB utilizáveis) |
| Swap | 8 GiB em zram, algoritmo lzo-rle |
| Armazenamento | NVMe SK hynix BC901, 512 GB, raiz em btrfs, 17 GiB livres |
| Sistema | Fedora 43 Workstation, kernel 7.2.7-100.fc43 |
| cgroup | v2 unificado; `cpu`, `io`, `memory` e `pids` delegados ao usuário |
| Formato | notebook |

## Confundidores conhecidos e o que foi feito

### 1. Núcleos heterogêneos

O processador combina núcleos de desempenho e de eficiência com frequências
máximas diferentes. Uma tarefa migrada entre os dois tipos muda de capacidade no
meio da medição, e a variação resultante seria atribuída, erradamente, à
contenção.

**Mitigação.** Todos os experimentos ficam confinados a uma partição de núcleos
de desempenho, escolhida automaticamente pela frequência máxima
(`cpus_desempenho` em `scripts/lib/comum.sh`). Nesta máquina a partição padrão é
`0,2,4,6`.

### 2. SMT

Cada núcleo físico de desempenho tem dois irmãos lógicos, que compartilham
unidades de execução. Colocar servidor e carga em irmãos do mesmo núcleo mediria
contenção de SMT, não disputa de escalonador, que é o objeto do estudo.

**Mitigação.** A partição usa um irmão lógico por núcleo físico
(`cpus_sem_smt`). Nesta máquina isso dá `0,2,4,6` em vez de `0,1,2,3`.

### 3. Frequência variável e turbo

Em repouso a máquina opera com governador `powersave` e turbo ligado. Durante um
piloto a frequência variou entre 893 MHz e 3998 MHz na mesma rodada.

**Mitigação.** `sudo -E scripts/env/fixar_host.sh` fixa o governador em
`performance` e desliga o turbo. Isso custa desempenho absoluto e compra
estabilidade, que é o que importa em um experimento comparativo. O verificador de
ambiente avisa quando a coleta começa sem essa fixação.

### 4. Temperatura alta e limitação térmica

O pacote da CPU marca entre 88 °C e 98 °C mesmo com carga baixa, e chegou a
100 °C durante o piloto. É um notebook com refrigeração limitada, e existe risco
real de limitação térmica no meio da coleta.

**Mitigação.** Três medidas combinadas: a ordem das execuções é sorteada, de modo
que a deriva térmica se distribua entre as configurações em vez de penalizar as
últimas; há um intervalo de resfriamento entre repetições
(`execucao.resfriamento_s`); e uma repetição só começa quando a temperatura está
abaixo de `execucao.temperatura_maxima_c`. A amplitude de temperatura observada
entra no relatório de cada rodada.

**Limitação que permanece.** Em uma coleta longa a limitação térmica pode
persistir mesmo com essas medidas. Se a amplitude no relatório for grande,
aumente o resfriamento ou colete em uma sala mais fria.

### 5. zram já em uso

Há 8 GiB de swap em zram e, na medição de referência, cerca de 4 GiB já estavam
ocupados. Compressão e descompressão consomem CPU, o que interfere justamente na
grandeza sob estudo.

**Mitigação.** O verificador avisa quando há mais de 512 MiB em swap. O
experimento de contenção de CPU usa pouca memória, então a pressão adicional é
baixa, mas convém fechar aplicações pesadas antes de coletar. O manifesto registra
o estado do swap no início e no fim.

### 6. Espaço em disco escasso

A partição raiz estava com 94 % de uso e cerca de 3,6 GiB livres. O btrfs degrada
quando está próximo do limite, e uma coleta interrompida por falta de espaço
perde a rodada inteira.

**Mitigação.** O verificador recusa a coleta abaixo de 2 GiB livres. Uma rodada
completa do desenho atual gera algo em torno de 100 MB, então o risco é de
convivência com outras coisas na máquina, não do experimento em si.

**Onde liberar espaço, em ordem de retorno:** as máquinas virtuais do VirtualBox
em `~/VirtualBox VMs` ocupavam 13 GiB; `docker system prune` recuperava cerca de
1 GiB; `~/Downloads` tinha 2,3 GiB.

### 7. Ruído de fundo

Durante a preparação, um processo alheio ao experimento consumia mais de 100 % de
CPU, e o daemon `usbmuxd` chegou a 43 %. Qualquer processo assim entra na medição
como se fosse carga do experimento.

**Mitigação.** O verificador aponta o maior consumidor de CPU e avisa acima de
15 %. `fixar_host.sh` para serviços conhecidamente ruidosos, como `packagekit` e
temporizadores de manutenção.

### 8. Controlador cpuset não delegado

Esta é a armadilha mais perigosa do ambiente, porque falha em silêncio. O
controlador `cpuset` não está entre os delegados ao gerenciador de sessão do
usuário. Em consequência, `systemd-run --user --scope -p AllowedCPUs=...` **aceita
a opção e não a aplica**, sem erro algum. Um experimento que confiasse nisso
mediria "isolamento de CPU" que nunca existiu.

**Mitigação.** A fixação de CPU usa `taskset`, que funciona sem privilégio. A
função `detectar_capacidades` em `scripts/lib/isolamento.sh` reporta o que
realmente funciona, e `conferir_mitigacao` verifica, com o processo já em
execução, que a mitigação pegou. Para delegar o `cpuset` e comparar as duas
formas de fixação, use
`scripts/setup/habilitar_recursos_privilegiados.sh`.

### 9. Prioridade de tempo real bloqueada

`RLIMIT_RTPRIO` está em zero, então `SCHED_FIFO` é negado e `nice` negativo
também. O perfil de prioridade consegue apenas rebaixar a carga concorrente, não
promover o servidor.

**Mitigação.** `scripts/setup/habilitar_recursos_privilegiados.sh` grava um
arquivo em `/etc/security/limits.d/`. Exige nova sessão de login. Sem isso, o
perfil `prioridade` continua válido, mas testa só metade do mecanismo, e isso
precisa constar no artigo.

### 10. Estatísticas da fila de execução

O segundo campo de `/proc/<pid>/schedstat` registra o tempo de espera da tarefa
na fila de execução quando o kernel foi compilado com `CONFIG_SCHED_INFO`. No
kernel 7.2.7 do hospedeiro ele permanece funcional mesmo com
`kernel.sched_schedstats=0`; isso foi confirmado com duas tarefas concorrentes
fixadas na mesma CPU. O piloto também registrou espera diferente de zero nessa
condição.

**Validação.** O teste será repetido dentro da VM antes da coleta. O valor de
`kernel.sched_schedstats` continua sendo registrado no manifesto, mas não é
tratado como requisito para essa métrica.

### 11. Contadores de hardware restritos

`kernel.perf_event_paranoid` está em 2, o que impede usar `perf` sem privilégio.

**Mitigação.** `fixar_host.sh` baixa o valor durante a coleta.
As métricas de `perf` são complementares: a explicação do artigo se sustenta em
`/proc/<pid>/schedstat` e `getrusage`, que não exigem privilégio.

### 12. Execução em máquina virtual

A coleta definitiva ocorrerá dentro de uma máquina virtual VirtualBox no
notebook do Alan. Nesse caso o
escalonador do hipervisor acrescenta uma camada de multiplexação que o experimento
não observa diretamente, e o tempo roubado passa a importar.

**Mitigação.** O manifesto registra `systemd-detect-virt` e o amostrador coleta a
coluna de tempo roubado de `/proc/stat`. O processo da VM será restrito aos
núcleos de desempenho no hospedeiro, e a configuração será registrada. Como o
VirtualBox não fixa cada vCPU a um núcleo físico, a migração pelo hospedeiro
permanece como ameaça à validade.

## Onde a coleta definitiva deve rodar

Decisão confirmada pelo grupo em 04/10/2026: VM VirtualBox no notebook do Alan.
A VM terá seis CPUs virtuais, 4 GiB de memória, disco dinâmico de 20 GiB e
Fedora Server 43. Quatro CPUs formarão a partição experimental e duas ficarão
para o sistema, o driver e os coletores. Frequência, turbo, temperatura e
afinidade do processo da VM serão controlados ou registrados no hospedeiro.
