#!/usr/bin/env bash
# ============================================================================
# restaurar_host.sh - devolve a maquina ao estado anterior a coleta.
#
# Uso: sudo -E scripts/env/restaurar_host.sh
#
# Le config/host/estado-anterior.env, gravado por fixar_host.sh. Rodar isto ao
# fim da sessao evita deixar o notebook com governor performance e turbo
# desligado, o que atrapalha o uso normal e queima bateria.
# ============================================================================
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../lib/comum.sh"

[[ $EUID -eq 0 ]] || morrer "precisa de root: sudo -E $0"

ESTADO="$DIR_CONFIG/host/estado-anterior.env"
[[ -f "$ESTADO" ]] || morrer "nao ha estado salvo em $ESTADO; nada a restaurar"

# shellcheck disable=SC1090
source "$ESTADO"
secao "Restaurando o host"

if [[ "${GOV_ANTERIOR:-na}" != "na" ]]; then
  for g in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do
    [[ -w "$g" ]] && echo "$GOV_ANTERIOR" > "$g" || true
  done
  log_ok "governor restaurado para $GOV_ANTERIOR"
fi

[[ "${NO_TURBO_ANTERIOR:-na}" != "na" && -w /sys/devices/system/cpu/intel_pstate/no_turbo ]] && {
  echo "$NO_TURBO_ANTERIOR" > /sys/devices/system/cpu/intel_pstate/no_turbo
  log_ok "no_turbo restaurado para $NO_TURBO_ANTERIOR"; }

[[ "${BOOST_ANTERIOR:-na}" != "na" && -w /sys/devices/system/cpu/cpufreq/boost ]] && {
  echo "$BOOST_ANTERIOR" > /sys/devices/system/cpu/cpufreq/boost; log_ok "boost restaurado"; }

[[ "${PARANOID_ANTERIOR:-na}" != "na" ]] && {
  echo "$PARANOID_ANTERIOR" > /proc/sys/kernel/perf_event_paranoid
  log_ok "perf_event_paranoid restaurado para $PARANOID_ANTERIOR"; }

[[ "${SCHEDSTATS_ANTERIOR:-na}" != "na" && -w /proc/sys/kernel/sched_schedstats ]] && {
  echo "$SCHEDSTATS_ANTERIOR" > /proc/sys/kernel/sched_schedstats
  log_ok "sched_schedstats restaurado para $SCHEDSTATS_ANTERIOR"; }

[[ "${SWAPPINESS_ANTERIOR:-na}" != "na" ]] && echo "$SWAPPINESS_ANTERIOR" > /proc/sys/vm/swappiness || true
[[ "${NMI_ANTERIOR:-na}" != "na" ]] && echo "$NMI_ANTERIOR" > /proc/sys/kernel/nmi_watchdog || true

for s in packagekit dnf-makecache.timer fstrim.timer; do
  systemctl start "$s" 2>/dev/null || true
done

mv "$ESTADO" "$ESTADO.$(date +%Y%m%d-%H%M%S).bak"
log_ok "host restaurado; snapshot arquivado"
