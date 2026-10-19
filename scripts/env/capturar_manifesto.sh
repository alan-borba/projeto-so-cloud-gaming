#!/usr/bin/env bash
# ============================================================================
# capturar_manifesto.sh - fotografa o ambiente de execucao em JSON.
#
# Uso: capturar_manifesto.sh [arquivo-de-saida]   (padrao: stdout)
#
# Roda antes e depois de cada rodada. A diferenca entre os dois manifestos
# denuncia deriva do ambiente durante a coleta: governor que voltou sozinho,
# turbo religado, swap que cresceu, disco que encheu, temperatura subindo.
#
# Este arquivo alimenta diretamente as secoes de Hardware, Software e
# Configuracao Experimental do artigo. Nao invente esses dados na escrita:
# leia daqui.
# ============================================================================
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../lib/comum.sh"
exigir_comando jq

saida="${1:-}"
if [[ -n "$saida" ]]; then
  mkdir -p "$(dirname "$saida")"
  exec >"$saida"
fi

_ler() { cat "$1" 2>/dev/null | tr -d '\n' || true; }

# Temperatura do pacote da CPU em graus Celsius, ou "na".
_temperatura_pacote() {
  local z t
  for z in /sys/class/thermal/thermal_zone*; do
    [[ "$(cat "$z/type" 2>/dev/null)" == "x86_pkg_temp" ]] || continue
    t="$(cat "$z/temp" 2>/dev/null)" && { awk -v t="$t" 'BEGIN{printf "%.1f", t/1000}'; return 0; }
  done
  for z in /sys/class/hwmon/hwmon*; do
    [[ "$(cat "$z/name" 2>/dev/null)" == "coretemp" ]] || continue
    t="$(cat "$z/temp1_input" 2>/dev/null)" && { awk -v t="$t" 'BEGIN{printf "%.1f", t/1000}'; return 0; }
  done
  printf 'na'
}
_ver() { command -v "$1" >/dev/null 2>&1 && { "$@" 2>&1 | head -1 || true; } || echo "ausente"; }

# --- CPU -------------------------------------------------------------------
cpu_modelo="$(lscpu | sed -nE 's/^Model name:[[:space:]]*(.*)$/\1/p;s/^Nome do modelo:[[:space:]]*(.*)$/\1/p' | head -1 || true)"
cpu_logicos="$(nproc --all)"
cpu_online="$(nproc)"
# Sem cpufreq (dentro da VM) o lscpu deixa MAXMHZ e MINMHZ vazios, o que geraria
# JSON invalido; nesse caso a frequencia vira null.
cpu_topologia="$(lscpu -e=CPU,CORE,SOCKET,MAXMHZ,MINMHZ 2>/dev/null | tail -n +2 \
  | awk '{gsub(",",".",$4); gsub(",",".",$5); if ($4 !~ /^[0-9.]+$/) $4 = "null"; if ($5 !~ /^[0-9.]+$/) $5 = "null"; printf "{\"cpu\":%s,\"nucleo\":%s,\"socket\":%s,\"mhz_max\":%s,\"mhz_min\":%s},", $1,$2,$3,$4,$5}' \
  | sed 's/,$//')"
cpu_governor="$(cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor 2>/dev/null | sort -u | paste -sd, - || echo indisponivel)"
cpu_driver="$(_ler /sys/devices/system/cpu/cpu0/cpufreq/scaling_driver)"
turbo_no_turbo="$(_ler /sys/devices/system/cpu/intel_pstate/no_turbo)"
turbo_boost="$(_ler /sys/devices/system/cpu/cpufreq/boost)"
freq_atual="$(awk -F: '/MHz/{gsub(/ /,"",$2); s+=$2; n++} END{if(n) printf "%.0f", s/n; else print 0}' /proc/cpuinfo)"
p_cores="$(cpus_desempenho)"
p_cores_sem_smt="$(cpus_sem_smt "$p_cores")"

# --- Memoria ---------------------------------------------------------------
mem_total_kb="$(awk '/^MemTotal:/{print $2}' /proc/meminfo)"
mem_disp_kb="$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)"
swap_total_kb="$(awk '/^SwapTotal:/{print $2}' /proc/meminfo)"
swap_livre_kb="$(awk '/^SwapFree:/{print $2}' /proc/meminfo)"
swappiness="$(_ler /proc/sys/vm/swappiness)"
thp="$(sed -nE 's/.*\[([a-z]+)\].*/\1/p' /sys/kernel/mm/transparent_hugepage/enabled 2>/dev/null)"
thp_defrag="$(sed -nE 's/.*\[([a-z ]+)\].*/\1/p' /sys/kernel/mm/transparent_hugepage/defrag 2>/dev/null)"
zram="$(zramctl --raw --noheadings -o NAME,DISKSIZE,DATA,COMPR,ALGORITHM 2>/dev/null \
  | awk '{printf "{\"dispositivo\":\"%s\",\"tamanho\":\"%s\",\"dados\":\"%s\",\"comprimido\":\"%s\",\"algoritmo\":\"%s\"},",$1,$2,$3,$4,$5}' | sed 's/,$//')"

# --- Armazenamento ---------------------------------------------------------
raiz_fs="$(findmnt -no FSTYPE / 2>/dev/null)"
raiz_opts="$(findmnt -no OPTIONS / 2>/dev/null)"
proj_livre_mib="$(espaco_livre_mib "$RAIZ_PROJETO")"
proj_uso_pct="$(df --output=pcent "$RAIZ_PROJETO" | tail -1 | tr -dc '0-9')"

# --- Kernel e politicas ----------------------------------------------------
perf_paranoid="$(_ler /proc/sys/kernel/perf_event_paranoid)"
sched_rt_runtime="$(_ler /proc/sys/kernel/sched_rt_runtime_us)"
nmi_watchdog="$(_ler /proc/sys/kernel/nmi_watchdog)"
sched_schedstats="$(_ler /proc/sys/kernel/sched_schedstats)"
virt="$(systemd-detect-virt 2>/dev/null || true)"
[[ -n "$virt" ]] || virt="desconhecido"
cgroup_tipo="$(stat -fc %T /sys/fs/cgroup 2>/dev/null)"
cgroup_delegados="$(_ler "/sys/fs/cgroup/user.slice/user-$(id -u).slice/user@$(id -u).service/cgroup.controllers")"
isolcpus="$(sed -nE 's/.*(isolcpus=[^ ]*).*/\1/p' /proc/cmdline)"
cmdline="$(_ler /proc/cmdline)"

# --- Estado instantaneo ----------------------------------------------------
carga="$(cut -d' ' -f1-3 /proc/loadavg)"
psi_cpu="$(awk '/^some/{print $2" "$3" "$4}' /proc/pressure/cpu 2>/dev/null | tr -d '\n')"
psi_io="$(awk '/^some/{print $2" "$3" "$4}' /proc/pressure/io 2>/dev/null | tr -d '\n')"
psi_mem="$(awk '/^some/{print $2" "$3" "$4}' /proc/pressure/memory 2>/dev/null | tr -d '\n')"
# Temperatura do pacote da CPU. Pegar o maximo entre todas as zonas termicas
# nao serve: a zona INT3400 reporta valor fixo e a TCPU_PCI acompanha o
# chipset. A medida certa e x86_pkg_temp, com coretemp como reserva.
temp_c="$(_temperatura_pacote)"
uptime_s="$(cut -d. -f1 /proc/uptime)"
processos="$(ls -d /proc/[0-9]* 2>/dev/null | wc -l)"

# --- Software --------------------------------------------------------------
ver_kernel="$(uname -r)"
ver_distro="$(sed -nE 's/^PRETTY_NAME="(.*)"$/\1/p' /etc/os-release | head -1 || true)"
ver_glibc="$(ldd --version 2>/dev/null | head -1 | awk '{print $NF}' || true)"

jq -n \
  --arg gerado_em      "$(date -Is)" \
  --arg host           "$(hostname)" \
  --arg usuario        "$(id -un)" \
  --arg rotulo         "${ROTULO_MANIFESTO:-}" \
  --arg run_id         "${RUN_ID:-}" \
  --arg commit         "$(commit_atual)" \
  --argjson repo_sujo  "$(repo_sujo && echo true || echo false)" \
  --arg virt           "$virt" \
  --arg distro         "$ver_distro" \
  --arg kernel         "$ver_kernel" \
  --arg glibc          "$ver_glibc" \
  --arg cmdline        "$cmdline" \
  --arg isolcpus       "$isolcpus" \
  --arg cpu_modelo     "$cpu_modelo" \
  --argjson cpu_logicos "$cpu_logicos" \
  --argjson cpu_online "$cpu_online" \
  --argjson topologia  "[${cpu_topologia:-}]" \
  --arg governor       "$cpu_governor" \
  --arg driver_freq    "$cpu_driver" \
  --arg no_turbo       "${turbo_no_turbo:-na}" \
  --arg boost          "${turbo_boost:-na}" \
  --argjson freq_media_mhz "${freq_atual:-0}" \
  --arg p_cores        "$p_cores" \
  --arg p_cores_sem_smt "$p_cores_sem_smt" \
  --argjson mem_total_kb "$mem_total_kb" \
  --argjson mem_disp_kb  "$mem_disp_kb" \
  --argjson swap_total_kb "$swap_total_kb" \
  --argjson swap_livre_kb "$swap_livre_kb" \
  --arg swappiness     "$swappiness" \
  --arg thp            "${thp:-na}" \
  --arg thp_defrag     "${thp_defrag:-na}" \
  --argjson zram       "[${zram:-}]" \
  --arg raiz_fs        "$raiz_fs" \
  --arg raiz_opts      "$raiz_opts" \
  --argjson livre_mib  "${proj_livre_mib:-0}" \
  --argjson uso_pct    "${proj_uso_pct:-0}" \
  --arg perf_paranoid  "$perf_paranoid" \
  --arg sched_rt_runtime_us "$sched_rt_runtime" \
  --arg nmi_watchdog   "$nmi_watchdog" \
  --arg sched_schedstats "${sched_schedstats:-na}" \
  --arg cgroup_tipo    "$cgroup_tipo" \
  --arg cgroup_delegados "$cgroup_delegados" \
  --arg particao_cpus "${CPUS_PARTICAO:-na}" \
  --arg servidor_cpus "${CPUS_SERVIDOR:-na}" \
  --arg carga_isolada_cpus "${CPUS_CARGA_ISOLADA:-na}" \
  --arg instrumentacao_cpus "${CPUS_INSTRUMENTACAO:-na}" \
  --arg carga          "$carga" \
  --arg psi_cpu        "$psi_cpu" \
  --arg psi_io         "$psi_io" \
  --arg psi_mem        "$psi_mem" \
  --arg temp_c         "${temp_c:-na}" \
  --argjson uptime_s   "${uptime_s:-0}" \
  --argjson processos  "${processos:-0}" \
  --arg v_gcc          "$(_ver gcc --version)" \
  --arg v_python       "$(_ver python3 -V)" \
  --arg v_stress_ng    "$(_ver stress-ng --version)" \
  --arg v_ffmpeg       "$(_ver ffmpeg -version)" \
  --arg v_perf         "$(_ver perf --version)" \
  --arg v_sysstat      "$(_ver pidstat -V)" \
  --arg v_systemd      "$(_ver systemctl --version)" \
  --arg v_docker       "$(_ver docker --version)" \
'{
  meta: { gerado_em: $gerado_em, host: $host, usuario: $usuario,
          rotulo: $rotulo, run_id: $run_id,
          git: { commit: $commit, arvore_suja: $repo_sujo } },
  sistema: { distro: $distro, kernel: $kernel, glibc: $glibc,
             virtualizacao: $virt, cmdline: $cmdline, isolcpus: $isolcpus,
             cgroup: { tipo: $cgroup_tipo, controladores_delegados: $cgroup_delegados },
             perf_event_paranoid: $perf_paranoid,
             sched_rt_runtime_us: $sched_rt_runtime_us,
             sched_schedstats: $sched_schedstats,
             nmi_watchdog: $nmi_watchdog },
  cpu: { modelo: $cpu_modelo, logicos: $cpu_logicos, online: $cpu_online,
         governor: $governor, driver_frequencia: $driver_freq,
         intel_pstate_no_turbo: $no_turbo, cpufreq_boost: $boost,
         frequencia_media_mhz: $freq_media_mhz,
         cpus_desempenho: $p_cores, cpus_desempenho_sem_smt: $p_cores_sem_smt,
         topologia: $topologia },
  memoria: { total_kb: $mem_total_kb, disponivel_kb: $mem_disp_kb,
             swap_total_kb: $swap_total_kb, swap_livre_kb: $swap_livre_kb,
             swappiness: $swappiness,
             transparent_hugepage: $thp, thp_defrag: $thp_defrag, zram: $zram },
  armazenamento: { raiz_fs: $raiz_fs, raiz_opcoes: $raiz_opts,
                   projeto_livre_mib: $livre_mib, projeto_uso_pct: $uso_pct },
  experimento: { particao_cpus: $particao_cpus,
                 servidor_cpus: $servidor_cpus,
                 carga_isolada_cpus: $carga_isolada_cpus,
                 instrumentacao_cpus: $instrumentacao_cpus },
  estado: { load_average: $carga, psi_cpu_some: $psi_cpu, psi_io_some: $psi_io,
            psi_memoria_some: $psi_mem, temperatura_max_c: $temp_c,
            uptime_s: $uptime_s, processos: $processos },
  software: { gcc: $v_gcc, python: $v_python, stress_ng: $v_stress_ng,
              ffmpeg: $v_ffmpeg, perf: $v_perf, sysstat: $v_sysstat,
              systemd: $v_systemd, docker: $v_docker }
}'
