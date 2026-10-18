# Validação da VM — `20261018-155329__notebook-alan`

Hospedeiro: 13th Gen Intel(R) Core(TM) i5-13450HX, Fedora Linux 43 (Workstation Edition), kernel 7.2.7-100.fc43.x86_64, governor `performance`, no_turbo `1`, VirtualBox 7.2.14r174565, processo da VM nas CPUs `0,2,4,6,8,10`.

## Mecanismos do convidado: 10 de 10 itens críticos

| Item | Crítico | Resultado | Evidência |
|---|---|---|---|
| Sistema do convidado | não | info | Fedora Linux 43 (Cloud Edition), kernel 7.2.11-100.fc43.x86_64 |
| Hipervisor visto de dentro | não | info | oracle; KVM |
| CPUs visíveis e threads por núcleo | não | info | 6 CPUs; 1 thread(s) por núcleo; 13th Gen Intel(R) Core(TM) i5-13450HX |
| Fonte de relógio | não | info | atual tsc; disponíveis tsc kvm-clock acpi_pm  |
| Temperatura e frequência visíveis no convidado | não | info | 0 zona(s) térmica(s), 0 arquivo(s) de cpufreq; sem eles, temperatura e frequência só podem ser lidas no hospedeiro |
| cgroup v2 montado em /sys/fs/cgroup | sim | sim | tipo cgroup2fs |
| Controladores cpu e cpuset delegados ao usuário | sim | sim | user@1000.service: cpuset cpu io memory pids |
| PSI de CPU disponível | sim | sim | some avg10=0.00 avg60=0.00 avg300=0.30 total=33662406 |
| Espera na fila em /proc/<pid>/schedstat | sim | sim | kernel.sched_schedstats=0; dois laços na CPU 1 esperaram 735 e 736 ms |
| SCHED_FIFO para o servidor (perfil prioridade) | sim | sim | chrt -f 20 aceito (RLIMIT_RTPRIO=99) |
| nice negativo sem sudo | não | sim | nice efetivo pedido -5, obtido -5 |
| Afinidade por taskset (afinidade e isolamento) | sim | sim | pedido 2, obtido 2 |
| AllowedCPUs do systemd aplicado de fato | não | sim | pedido 3, obtido 3 |
| cpu.max de 200% num único grupo com 4 processos | sim | sim | cpu.max=200000 100000; 7 processos no grupo; nr_throttled=31; uso efetivo 2,03 CPUs de 4 disponíveis |
| cpu.weight 10000 e 1 aplicados nos grupos | sim | sim | lidos 10000 e 1 |
| Parcela de CPU do grupo de peso 10000 contra o de peso 1 na mesma CPU | não | sim | peso 10000 recebeu 100,00% da CPU 2 em 3 s (3024 ms contra 0 ms) |
| Gerador de carga stress-ng | sim | sim | stress-ng, version 0.21.04 (gcc 15.2.1, x86_64 Linux 7.2.11-100.fc43.x86_64) |
| Versões das ferramentas de compilação e análise | não | info | gcc 15.3.1; make 4.4.1; python3 3.14.8; uv 0.12.19; jq 1.8.1 |
| Tempo roubado acumulado desde o boot (/proc/stat) | não | info | 0 ticks; o teste com o hospedeiro ocupado está em medir_ameacas.sh |
| Espaço livre para uma rodada completa (2 GiB ou mais) | sim | sim | 16863 MiB livres em /home/so |

## Baseline sob três condições do hospedeiro

| Condição | Rep. | Latência média (ms) | p99 (ms) [IC 95%] | CV do p99 (%) | Prazos perdidos (%) | Espera na fila (ms/quadro) | CPU por quadro (ms) | Tempo roubado (%) | PSI CPU (%) | Iterações de render |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| hospedeiro ocioso | 5 | 9,89 | 11,72 [10,48; 13,30] | 15,1 | 0,0 | 0,000 | 9,71 | 0,0 | 0,1 | 31–32 |
| hospedeiro ocupado fora da VM | 5 | 13,31 | 28,73 [13,38; 57,00] | 108,6 | 1,9 | 0,001 | 12,88 | 0,0 | 0,1 | 32–32 |
| hospedeiro ocupado em todas as CPUs | 5 | 6139,04 | 10612,76 [10264,26; 10984,27] | 4,4 | 100,0 | 0,006 | 30,81 | 0,0 | 0,0 | 31–32 |

## Por repetição

| Condição | Rep. | Quadros | Média (ms) | p99 (ms) | Máx. (ms) | Perdidos (%) | Espera (ms/quadro) | CPU/quadro (ms) | Roubado (%) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ocioso | 1 | 1200 | 10,00 | 12,67 | 13,57 | 0,0 | 0,000 | 9,82 | 0,0 |
| ocioso | 2 | 1200 | 9,15 | 10,05 | 11,51 | 0,0 | 0,001 | 8,98 | 0,0 |
| ocioso | 3 | 1200 | 9,95 | 10,75 | 12,24 | 0,0 | 0,000 | 9,76 | 0,0 |
| ocioso | 4 | 1200 | 10,26 | 14,36 | 16,71 | 0,1 | 0,000 | 10,06 | 0,0 |
| ocioso | 5 | 1200 | 10,11 | 10,79 | 14,74 | 0,0 | 0,001 | 9,93 | 0,0 |
| fora-da-vm | 1 | 1200 | 13,11 | 18,84 | 29,52 | 2,3 | 0,001 | 12,95 | 0,0 |
| fora-da-vm | 2 | 1200 | 14,94 | 84,38 | 106,87 | 6,8 | 0,002 | 13,13 | 0,0 |
| fora-da-vm | 3 | 1200 | 12,86 | 13,99 | 18,86 | 0,3 | 0,001 | 12,80 | 0,0 |
| fora-da-vm | 4 | 1200 | 12,84 | 13,42 | 20,06 | 0,1 | 0,000 | 12,77 | 0,0 |
| fora-da-vm | 5 | 1200 | 12,78 | 13,03 | 17,51 | 0,1 | 0,001 | 12,75 | 0,0 |
| todas | 1 | 616 | 6485,64 | 11229,56 | 11309,86 | 100,0 | 0,017 | 32,53 | 0,0 |
| todas | 2 | 634 | 6271,14 | 10907,29 | 10996,18 | 100,0 | 0,002 | 31,64 | 0,0 |
| todas | 3 | 661 | 6020,27 | 10404,64 | 10524,11 | 100,0 | 0,002 | 30,33 | 0,0 |
| todas | 4 | 657 | 6130,19 | 10519,18 | 10606,61 | 100,0 | 0,002 | 30,22 | 0,0 |
| todas | 5 | 684 | 5787,97 | 10003,12 | 10087,51 | 100,0 | 0,006 | 29,33 | 0,0 |
