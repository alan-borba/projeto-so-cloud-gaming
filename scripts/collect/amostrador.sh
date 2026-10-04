#!/usr/bin/env bash
# ============================================================================
# amostrador.sh - coleta periodica de metricas de sistema, processo e cgroup.
#
# Uso:
#   amostrador.sh --saida-dir DIR [--intervalo 0.2] [--duracao 0]
#                 [--pid PID] [--cgroup CAMINHO] [--rotulo TXT]
#
# Escreve tres arquivos em DIR: sistema.csv, processo.csv e cgroup.csv.
#
# Decisao de projeto: um unico laco coleta as tres familias de metricas. Tres
# amostradores independentes custariam tres vezes mais trocas de contexto e
# entregariam carimbos de tempo desalinhados, o que impediria cruzar, no mesmo
# instante, a pressao de CPU do sistema com o estrangulamento do cgroup.
#
# O laco usa apenas builtins do bash. Nenhum `date`, `cat`, `awk` ou subshell
# roda por amostra, porque o custo do proprio observador entraria na medida.
# O timestamp vem de EPOCHREALTIME, que nao cria processo.
# ============================================================================
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../lib/comum.sh"

saida_dir=""; intervalo="0.2"; duracao=0; pid_alvo=""; cgroup=""; rotulo=""
cpus_freq="0,12"

while (( $# )); do
  case "$1" in
    --saida-dir) saida_dir="$2"; shift 2 ;;
    --intervalo) intervalo="$2"; shift 2 ;;
    --duracao)   duracao="$2"; shift 2 ;;
    --pid)       pid_alvo="$2"; shift 2 ;;
    --cgroup)    cgroup="$2"; shift 2 ;;
    --rotulo)    rotulo="$2"; shift 2 ;;
    --cpus-freq) cpus_freq="$2"; shift 2 ;;
    *) morrer "opcao desconhecida: $1" ;;
  esac
done
[[ -n "$saida_dir" ]] || morrer "--saida-dir e obrigatorio"
mkdir -p "$saida_dir"

f_sistema="$saida_dir/sistema.csv"
f_processo="$saida_dir/processo.csv"
f_cgroup="$saida_dir/cgroup.csv"

# ---------------------------------------------------------------------------
# Localiza a zona termica do pacote uma unica vez, fora do laco.
# ---------------------------------------------------------------------------
arq_temp=""
for z in /sys/class/thermal/thermal_zone*; do
  if [[ "$(cat "$z/type" 2>/dev/null)" == "x86_pkg_temp" ]]; then arq_temp="$z/temp"; break; fi
done
[[ -z "$arq_temp" && -r /sys/class/hwmon/hwmon0/temp1_input ]] && {
  for h in /sys/class/hwmon/hwmon*; do
    [[ "$(cat "$h/name" 2>/dev/null)" == "coretemp" ]] && { arq_temp="$h/temp1_input"; break; }
  done; }

IFS=',' read -ra lista_freq <<< "$cpus_freq"
arqs_freq=()
for c in "${lista_freq[@]}"; do
  a="/sys/devices/system/cpu/cpu$c/cpufreq/scaling_cur_freq"
  [[ -r "$a" ]] && arqs_freq+=("$a")
done

# ---------------------------------------------------------------------------
# Leitores sem fork. Cada um preenche variaveis globais.
# ---------------------------------------------------------------------------
declare -a cpu_campos=()
st_ctxt=0; st_intr=0; st_running=0; st_blocked=0

ler_proc_stat() {
  local linha campo
  cpu_campos=(); st_ctxt=0; st_intr=0; st_running=0; st_blocked=0
  while read -r linha; do
    case "$linha" in
      "cpu "*)      read -ra cpu_campos <<< "${linha#cpu }" ;;
      "ctxt "*)     st_ctxt="${linha#ctxt }" ;;
      "intr "*)     campo="${linha#intr }"; st_intr="${campo%% *}" ;;
      "procs_running "*) st_running="${linha#procs_running }" ;;
      "procs_blocked "*) st_blocked="${linha#procs_blocked }" ;;
    esac
  done < /proc/stat
}

# Le o campo "total=" da linha "some" de um arquivo PSI. O total acumulado em
# microssegundos e melhor que as medias moveis para calcular a pressao de uma
# janela especifica: basta subtrair as pontas.
psi_total() {
  local arq="$1" linha
  while read -r linha; do
    if [[ "$linha" == some* ]]; then
      linha="${linha##*total=}"
      printf '%s' "${linha%% *}"
      return 0
    fi
  done < "$arq" 2>/dev/null
  printf '0'
}

# Igual a psi_total, mas na linha "full", que so existe para io e memoria.
psi_total_full() {
  local arq="$1" linha
  while read -r linha; do
    if [[ "$linha" == full* ]]; then
      linha="${linha##*total=}"
      printf '%s' "${linha%% *}"
      return 0
    fi
  done < "$arq" 2>/dev/null
  printf '0'
}

ler_arquivo() { local v=""; [[ -r "$1" ]] && read -r v < "$1" 2>/dev/null; printf '%s' "${v:-0}"; }

# /proc/<pid>/stat: o nome do processo pode conter espacos e parenteses, entao
# o parse comeca depois do ultimo ')'.
pr_utime=0; pr_stime=0; pr_threads=0; pr_rss=0; pr_cpu=-1; pr_estado="?"
ler_proc_pid_stat() {
  local linha resto campos
  [[ -r "/proc/$1/stat" ]] || return 1
  read -r linha < "/proc/$1/stat" || return 1
  resto="${linha#*) }"
  read -ra campos <<< "$resto"
  pr_estado="${campos[0]}"
  pr_utime="${campos[11]}"     # utime  = campo 14 do arquivo
  pr_stime="${campos[12]}"     # stime  = campo 15
  pr_threads="${campos[17]}"   # num_threads = campo 20
  pr_rss="${campos[21]}"       # rss em paginas = campo 24
  pr_cpu="${campos[36]}"       # processor = campo 39
  return 0
}

pr_run=0; pr_wait=0; pr_slices=0
ler_schedstat() {
  local linha campos
  pr_run=0; pr_wait=0; pr_slices=0
  [[ -r "/proc/$1/schedstat" ]] || return 1
  read -r linha < "/proc/$1/schedstat" || return 1
  read -ra campos <<< "$linha"
  pr_run="${campos[0]:-0}"; pr_wait="${campos[1]:-0}"; pr_slices="${campos[2]:-0}"
  return 0
}

pr_nvcsw=0; pr_nivcsw=0
ler_status_ctx() {
  local linha
  pr_nvcsw=0; pr_nivcsw=0
  [[ -r "/proc/$1/status" ]] || return 1
  while read -r linha; do
    case "$linha" in
      voluntary_ctxt_switches:*)    pr_nvcsw="${linha##*[[:space:]]}" ;;
      nonvoluntary_ctxt_switches:*) pr_nivcsw="${linha##*[[:space:]]}"; break ;;
    esac
  done < "/proc/$1/status"
  return 0
}

# cpu.stat do cgroup v2: chaves em microssegundos, uma por linha.
cg_usage=0; cg_user=0; cg_system=0; cg_periods=0; cg_throttled=0; cg_throttled_us=0
ler_cgroup_cpu_stat() {
  local linha chave valor
  cg_usage=0; cg_user=0; cg_system=0; cg_periods=0; cg_throttled=0; cg_throttled_us=0
  [[ -r "$1/cpu.stat" ]] || return 1
  while read -r chave valor; do
    case "$chave" in
      usage_usec)     cg_usage="$valor" ;;
      user_usec)      cg_user="$valor" ;;
      system_usec)    cg_system="$valor" ;;
      nr_periods)     cg_periods="$valor" ;;
      nr_throttled)   cg_throttled="$valor" ;;
      throttled_usec) cg_throttled_us="$valor" ;;
    esac
  done < "$1/cpu.stat"
  return 0
}

# ---------------------------------------------------------------------------
# Cabecalhos
# ---------------------------------------------------------------------------
{
  echo "# amostrador=sistema"
  echo "# rotulo=$rotulo"
  echo "# intervalo_s=$intervalo"
  echo "# cpus_freq=$cpus_freq"
  echo "t_epoch,t_rel_s,cpu_uso_pct,cpu_user_pct,cpu_sys_pct,cpu_iowait_pct,cpu_steal_pct,cpu_idle_pct,ctx_switches,interrupcoes,procs_running,procs_blocked,psi_cpu_some_us,psi_io_some_us,psi_mem_some_us,psi_mem_full_us,temp_pkg_c,freq_mhz,load1"
} > "$f_sistema"

if [[ -n "$pid_alvo" ]]; then
  {
    echo "# amostrador=processo"
    echo "# pid=$pid_alvo"
    echo "# rotulo=$rotulo"
    echo "t_epoch,t_rel_s,utime_ticks,stime_ticks,cpu_pct,ctx_voluntario,ctx_involuntario,exec_ns,espera_runqueue_ns,fatias,cpu_atual,rss_kb,threads,estado"
  } > "$f_processo"
fi

if [[ -n "$cgroup" ]]; then
  {
    echo "# amostrador=cgroup"
    echo "# caminho=$cgroup"
    echo "# rotulo=$rotulo"
    echo "t_epoch,t_rel_s,usage_us,user_us,system_us,periodos,estrangulamentos,estrangulado_us,psi_cpu_some_us"
  } > "$f_cgroup"
fi

# ---------------------------------------------------------------------------
# Estado inicial para os deltas
# ---------------------------------------------------------------------------
ler_proc_stat
ant_cpu=("${cpu_campos[@]}"); ant_ctxt="$st_ctxt"; ant_intr="$st_intr"
ant_psi_cpu="$(psi_total /proc/pressure/cpu)"
ant_psi_io="$(psi_total /proc/pressure/io)"
ant_psi_mem="$(psi_total /proc/pressure/memory)"
ant_psi_mem_full="$(psi_total_full /proc/pressure/memory)"

ant_utime=0; ant_stime=0; ant_nvcsw=0; ant_nivcsw=0; ant_run=0; ant_wait=0; ant_slices=0
if [[ -n "$pid_alvo" ]] && ler_proc_pid_stat "$pid_alvo"; then
  ant_utime="$pr_utime"; ant_stime="$pr_stime"
  ler_schedstat "$pid_alvo"; ant_run="$pr_run"; ant_wait="$pr_wait"; ant_slices="$pr_slices"
  ler_status_ctx "$pid_alvo"; ant_nvcsw="$pr_nvcsw"; ant_nivcsw="$pr_nivcsw"
fi

ant_cg_usage=0; ant_cg_user=0; ant_cg_sys=0; ant_cg_per=0; ant_cg_thr=0; ant_cg_thr_us=0; ant_cg_psi=0
if [[ -n "$cgroup" ]] && ler_cgroup_cpu_stat "$cgroup"; then
  ant_cg_usage="$cg_usage"; ant_cg_user="$cg_user"; ant_cg_sys="$cg_system"
  ant_cg_per="$cg_periods"; ant_cg_thr="$cg_throttled"; ant_cg_thr_us="$cg_throttled_us"
  ant_cg_psi="$(psi_total "$cgroup/cpu.pressure")"
fi

t0="${EPOCHREALTIME/,/.}"
us_t0=$(( ${t0%.*} * 1000000 + 10#${t0#*.} ))
tick_hz=$(getconf CLK_TCK)
parar=0
trap 'parar=1' INT TERM

log_info "amostrador ativo: intervalo=${intervalo}s destino=$saida_dir${pid_alvo:+ pid=$pid_alvo}${cgroup:+ cgroup=$cgroup}"

# ---------------------------------------------------------------------------
# Laco de coleta
# ---------------------------------------------------------------------------
while (( parar == 0 )); do
  sleep "$intervalo"
  (( parar )) && break

  agora="${EPOCHREALTIME/,/.}"
  # Subtrair so a parte inteira e colar a fracao atual erra ate um segundo
  # quando ha emprestimo. A conta e feita em microssegundos inteiros.
  us_agora=$(( ${agora%.*} * 1000000 + 10#${agora#*.} ))
  d_us=$(( us_agora - us_t0 ))
  printf -v t_rel '%d.%06d' $(( d_us / 1000000 )) $(( d_us % 1000000 ))

  # --- sistema -------------------------------------------------------------
  ler_proc_stat
  soma_delta=0; declare -a delta=()
  for i in "${!cpu_campos[@]}"; do
    d=$(( cpu_campos[i] - ${ant_cpu[i]:-0} ))
    (( d < 0 )) && d=0
    delta[i]=$d
    soma_delta=$(( soma_delta + d ))
  done
  (( soma_delta == 0 )) && soma_delta=1
  # Campos de /proc/stat: 0 user 1 nice 2 system 3 idle 4 iowait 5 irq
  # 6 softirq 7 steal
  idle_total=$(( ${delta[3]:-0} + ${delta[4]:-0} ))
  uso_pct=$(( (100 * (soma_delta - idle_total)) / soma_delta ))
  user_pct=$(( (100 * (${delta[0]:-0} + ${delta[1]:-0})) / soma_delta ))
  sys_pct=$(( (100 * (${delta[2]:-0} + ${delta[5]:-0} + ${delta[6]:-0})) / soma_delta ))
  iow_pct=$(( (100 * ${delta[4]:-0}) / soma_delta ))
  steal_pct=$(( (100 * ${delta[7]:-0}) / soma_delta ))
  idle_pct=$(( (100 * ${delta[3]:-0}) / soma_delta ))

  d_ctxt=$(( st_ctxt - ant_ctxt )); d_intr=$(( st_intr - ant_intr ))
  ant_cpu=("${cpu_campos[@]}"); ant_ctxt="$st_ctxt"; ant_intr="$st_intr"

  psi_cpu="$(psi_total /proc/pressure/cpu)"
  psi_io="$(psi_total /proc/pressure/io)"
  psi_mem="$(psi_total /proc/pressure/memory)"
  d_psi_cpu=$(( psi_cpu - ant_psi_cpu )); ant_psi_cpu="$psi_cpu"
  d_psi_io=$(( psi_io - ant_psi_io ));    ant_psi_io="$psi_io"
  d_psi_mem=$(( psi_mem - ant_psi_mem )); ant_psi_mem="$psi_mem"
  psi_mem_full="$(psi_total_full /proc/pressure/memory)"
  d_psi_mem_full=$(( psi_mem_full - ant_psi_mem_full )); ant_psi_mem_full="$psi_mem_full"

  temp="0"
  [[ -n "$arq_temp" ]] && { read -r temp < "$arq_temp" 2>/dev/null || temp=0; temp=$(( temp / 1000 )); }

  freq_soma=0; freq_n=0
  for a in "${arqs_freq[@]}"; do
    read -r fv < "$a" 2>/dev/null || continue
    freq_soma=$(( freq_soma + fv / 1000 )); freq_n=$(( freq_n + 1 ))
  done
  (( freq_n > 0 )) && freq_media=$(( freq_soma / freq_n )) || freq_media=0

  read -r l1 _ < /proc/loadavg

  printf '%s,%s,%d,%d,%d,%d,%d,%d,%d,%d,%s,%s,%d,%d,%d,%d,%s,%d,%s\n' \
    "$agora" "$t_rel" "$uso_pct" "$user_pct" "$sys_pct" "$iow_pct" "$steal_pct" "$idle_pct" \
    "$d_ctxt" "$d_intr" "$st_running" "$st_blocked" \
    "$d_psi_cpu" "$d_psi_io" "$d_psi_mem" "$d_psi_mem_full" \
    "$temp" "$freq_media" "$l1" >> "$f_sistema"

  # --- processo ------------------------------------------------------------
  if [[ -n "$pid_alvo" ]]; then
    if ler_proc_pid_stat "$pid_alvo"; then
      ler_schedstat "$pid_alvo"; ler_status_ctx "$pid_alvo"
      d_ut=$(( pr_utime - ant_utime )); d_st=$(( pr_stime - ant_stime ))
      cpu_pct=$(( (100 * (d_ut + d_st)) / (tick_hz > 0 ? tick_hz : 100) ))
      printf '%s,%s,%d,%d,%d,%d,%d,%d,%d,%d,%s,%d,%s,%s\n' \
        "$agora" "$t_rel" "$d_ut" "$d_st" "$cpu_pct" \
        "$(( pr_nvcsw - ant_nvcsw ))" "$(( pr_nivcsw - ant_nivcsw ))" \
        "$(( pr_run - ant_run ))" "$(( pr_wait - ant_wait ))" "$(( pr_slices - ant_slices ))" \
        "$pr_cpu" "$(( pr_rss * 4 ))" "$pr_threads" "$pr_estado" >> "$f_processo"
      ant_utime="$pr_utime"; ant_stime="$pr_stime"
      ant_nvcsw="$pr_nvcsw"; ant_nivcsw="$pr_nivcsw"
      ant_run="$pr_run"; ant_wait="$pr_wait"; ant_slices="$pr_slices"
    else
      # O processo alvo terminou: encerra a coleta em vez de gerar linhas vazias.
      log_debug "pid $pid_alvo desapareceu; encerrando amostragem"
      break
    fi
  fi

  # --- cgroup --------------------------------------------------------------
  if [[ -n "$cgroup" ]] && ler_cgroup_cpu_stat "$cgroup"; then
    cg_psi="$(psi_total "$cgroup/cpu.pressure")"
    printf '%s,%s,%d,%d,%d,%d,%d,%d,%d\n' \
      "$agora" "$t_rel" \
      "$(( cg_usage - ant_cg_usage ))" "$(( cg_user - ant_cg_user ))" \
      "$(( cg_system - ant_cg_sys ))" "$(( cg_periods - ant_cg_per ))" \
      "$(( cg_throttled - ant_cg_thr ))" "$(( cg_throttled_us - ant_cg_thr_us ))" \
      "$(( cg_psi - ant_cg_psi ))" >> "$f_cgroup"
    ant_cg_usage="$cg_usage"; ant_cg_user="$cg_user"; ant_cg_sys="$cg_system"
    ant_cg_per="$cg_periods"; ant_cg_thr="$cg_throttled"; ant_cg_thr_us="$cg_throttled_us"
    ant_cg_psi="$cg_psi"
  fi

  if (( duracao > 0 )); then
    decorrido="${t_rel%%.*}"
    (( decorrido >= duracao )) && break
  fi
done

log_info "amostrador encerrado ($(( $(grep -c '' "$f_sistema") - 5 )) amostras de sistema)"
