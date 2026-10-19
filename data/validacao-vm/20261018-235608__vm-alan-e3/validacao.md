# Validação do convidado

Gerado por `scripts/vm/validar_convidado.sh` em 18/10/2026 23:56.

| Item | Crítico | Resultado | Evidência |
|---|---|---|---|
| Sistema do convidado | não | info | Fedora Linux 43 (Cloud Edition), kernel 7.2.11-100.fc43.x86_64 |
| Hipervisor visto de dentro | não | info | oracle; KVM |
| CPUs visíveis e threads por núcleo | não | info | 6 CPUs; 1 thread(s) por núcleo; 13th Gen Intel(R) Core(TM) i5-13450HX |
| Fonte de relógio | não | info | atual tsc; disponíveis tsc kvm-clock acpi_pm  |
| Temperatura e frequência visíveis no convidado | não | info | 0 zona(s) térmica(s), 0 arquivo(s) de cpufreq; sem eles, temperatura e frequência só podem ser lidas no hospedeiro |
| cgroup v2 montado em /sys/fs/cgroup | sim | sim | tipo cgroup2fs |
| Controladores cpu e cpuset delegados ao usuário | sim | sim | user@1000.service: cpuset cpu io memory pids |
| PSI de CPU disponível | sim | sim | some avg10=0.92 avg60=0.49 avg300=0.14 total=758197 |
| Espera na fila em /proc/<pid>/schedstat | sim | sim | kernel.sched_schedstats=0; dois laços na CPU 1 esperaram 876 e 872 ms |
| SCHED_FIFO para o servidor (perfil prioridade) | sim | sim | chrt -f 20 aceito (RLIMIT_RTPRIO=99) |
| nice negativo sem sudo | não | sim | nice efetivo pedido -5, obtido -5 |
| Afinidade por taskset (afinidade e isolamento) | sim | sim | pedido 2, obtido 2 |
| AllowedCPUs do systemd aplicado de fato | não | sim | pedido 3, obtido 3 |
| cpu.max de 200% num único grupo com 4 processos | sim | sim | cpu.max=200000 100000; 7 processos no grupo; nr_throttled=34; uso efetivo 2,07 CPUs de 4 disponíveis |
| Cota de 200% entregue por inteiro (uso entre 1,7 e 2,3 CPUs) | não | sim | uso efetivo 2,07 CPUs; abaixo de 1,7, o grupo usou menos que a cota (na VirtualBox isso oscila entre execuções seguidas) |
| cpu.weight 10000 e 1 aplicados nos grupos | sim | sim | lidos 10000 e 1 |
| Parcela de CPU do grupo de peso 10000 contra o de peso 1 na mesma CPU | não | sim | peso 10000 recebeu 100,00% da CPU 2 em 3 s (3031 ms contra 0 ms) |
| Gerador de carga stress-ng | sim | sim | stress-ng, version 0.21.04 (gcc 15.2.1, x86_64 Linux 7.2.11-100.fc43.x86_64) |
| Versões das ferramentas de compilação e análise | não | info | gcc 15.3.1; make 4.4.1; python3 3.14.8; uv 0.12.19; jq 1.8.1 |
| Tempo roubado acumulado desde o boot (/proc/stat) | não | info | 0 ticks; o teste com o hospedeiro ocupado está em medir_ameacas.sh |
| Espaço livre para uma rodada completa (2 GiB ou mais) | sim | sim | 16726 MiB livres em /home/so |
