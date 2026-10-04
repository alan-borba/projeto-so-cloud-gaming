#!/usr/bin/env bash
# ============================================================================
# fixar_host.sh - coloca a maquina em estado deterministico antes da coleta.
#
# Uso: sudo -E scripts/env/fixar_host.sh
#
# Por que isto e obrigatorio neste projeto: a maquina de medicao e um
# notebook que, em repouso, ja marca cerca de 88 graus no pacote da CPU. Com
# o governor em powersave e o turbo ligado, a frequencia varia conforme
# temperatura e bateria. Sem fixar o estado, a variacao de frame time medida
# seria de frequencia, nao de contencao, e o experimento perderia validade
# interna.
#
# O estado anterior e salvo em config/host/estado-anterior.env para que
# restaurar_host.sh devolva a maquina exatamente como estava.
# ============================================================================
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../lib/comum.sh"

[[ $EUID -eq 0 ]] || morrer "precisa de root: sudo -E $0"

ESTADO="$DIR_CONFIG/host/estado-anterior.env"
mkdir -p "$(dirname "$ESTADO")"

GOVERNOR_ALVO="${GOVERNOR_ALVO:-performance}"
DESLIGAR_TURBO="${DESLIGAR_TURBO:-1}"
PERF_PARANOID_ALVO="${PERF_PARANOID_ALVO:--1}"

secao "Fixando o host para medicao"

# --- salva o estado atual, uma unica vez por ciclo -------------------------
if [[ ! -f "$ESTADO" ]]; then
  {
    echo "# gerado por fixar_host.sh em $(date -Is)"
    echo "GOV_ANTERIOR=$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null || echo na)"
    echo "NO_TURBO_ANTERIOR=$(cat /sys/devices/system/cpu/intel_pstate/no_turbo 2>/dev/null || echo na)"
    echo "BOOST_ANTERIOR=$(cat /sys/devices/system/cpu/cpufreq/boost 2>/dev/null || echo na)"
    echo "PARANOID_ANTERIOR=$(cat /proc/sys/kernel/perf_event_paranoid 2>/dev/null || echo na)"
    echo "SWAPPINESS_ANTERIOR=$(cat /proc/sys/vm/swappiness 2>/dev/null || echo na)"
    echo "NMI_ANTERIOR=$(cat /proc/sys/kernel/nmi_watchdog 2>/dev/null || echo na)"
    echo "THP_ANTERIOR=$(sed -nE 's/.*\[([a-z]+)\].*/\1/p' /sys/kernel/mm/transparent_hugepage/enabled 2>/dev/null || echo na)"
    echo "SCHEDSTATS_ANTERIOR=$(cat /proc/sys/kernel/sched_schedstats 2>/dev/null || echo na)"
  } > "$ESTADO"
  log_info "estado anterior salvo em $ESTADO"
else
  log_aviso "$ESTADO ja existe; mantendo o snapshot original (restaure antes de fixar de novo)"
fi

# --- governor --------------------------------------------------------------
aplicados=0
for g in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do
  [[ -w "$g" ]] || continue
  if grep -qw "$GOVERNOR_ALVO" "$(dirname "$g")/scaling_available_governors" 2>/dev/null; then
    echo "$GOVERNOR_ALVO" > "$g" && aplicados=$(( aplicados + 1 )) || true
  fi
done
log_ok "governor '$GOVERNOR_ALVO' aplicado em $aplicados CPUs"

# --- turbo -----------------------------------------------------------------
# Com o pacote proximo de 90 graus o turbo entra e sai o tempo todo. Desligar
# custa desempenho absoluto e compra estabilidade, que e o que importa aqui.
if [[ "$DESLIGAR_TURBO" == "1" ]]; then
  if [[ -w /sys/devices/system/cpu/intel_pstate/no_turbo ]]; then
    echo 1 > /sys/devices/system/cpu/intel_pstate/no_turbo
    log_ok "turbo desligado (intel_pstate/no_turbo=1)"
  elif [[ -w /sys/devices/system/cpu/cpufreq/boost ]]; then
    echo 0 > /sys/devices/system/cpu/cpufreq/boost
    log_ok "boost desligado (cpufreq/boost=0)"
  else
    log_aviso "nao ha interface para desligar o turbo; registre isso nas ameacas a validacao"
  fi
fi

# --- estatisticas do escalonador -------------------------------------------
# Sem kernel.sched_schedstats=1 o campo de tempo de espera na runqueue em
# /proc/<pid>/schedstat fica zerado. Essa e a metrica que liga contencao de
# CPU a latencia da aplicacao, ou seja, o cerne da explicacao do artigo.
if [[ -w /proc/sys/kernel/sched_schedstats ]]; then
  echo 1 > /proc/sys/kernel/sched_schedstats
  log_ok "sched_schedstats = 1 (tempo de espera na runqueue passa a ser contabilizado)"
else
  log_aviso "sched_schedstats indisponivel; o tempo de espera na runqueue ficara zerado"
fi

# --- contadores de desempenho ---------------------------------------------
if [[ -w /proc/sys/kernel/perf_event_paranoid ]]; then
  echo "$PERF_PARANOID_ALVO" > /proc/sys/kernel/perf_event_paranoid
  log_ok "perf_event_paranoid = $PERF_PARANOID_ALVO"
fi

# --- page cache ------------------------------------------------------------
sync
echo 3 > /proc/sys/vm/drop_caches 2>/dev/null && log_ok "page cache esvaziado" || log_aviso "nao foi possivel esvaziar o page cache"

# --- watchdog --------------------------------------------------------------
# O NMI watchdog gera interrupcoes periodicas em todas as CPUs e adiciona
# ruido na cauda da latencia.
[[ -w /proc/sys/kernel/nmi_watchdog ]] && { echo 0 > /proc/sys/kernel/nmi_watchdog; log_ok "nmi_watchdog desligado"; }

# --- servicos ruidosos -----------------------------------------------------
for s in packagekit dnf-makecache.timer fstrim.timer tracker-miner-fs-3; do
  systemctl is-active --quiet "$s" 2>/dev/null && { systemctl stop "$s" 2>/dev/null && log_ok "servico $s parado" || true; }
done

secao "Estado resultante"
printf 'governor        : %s\n' "$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null)"
printf 'no_turbo        : %s\n' "$(cat /sys/devices/system/cpu/intel_pstate/no_turbo 2>/dev/null || echo na)"
printf 'perf_paranoid   : %s\n' "$(cat /proc/sys/kernel/perf_event_paranoid)"
printf 'sched_schedstats: %s\n' "$(cat /proc/sys/kernel/sched_schedstats 2>/dev/null || echo na)"
printf 'temperatura pkg : %s C\n' "$(for z in /sys/class/thermal/thermal_zone*; do [[ "$(cat $z/type 2>/dev/null)" == x86_pkg_temp ]] && awk '{printf "%.1f", $1/1000}' "$z/temp"; done)"
log_ok "host fixado. Rode scripts/env/restaurar_host.sh ao terminar a coleta."
