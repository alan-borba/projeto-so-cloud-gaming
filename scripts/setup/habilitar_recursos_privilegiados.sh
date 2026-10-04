#!/usr/bin/env bash
# ============================================================================
# habilitar_recursos_privilegiados.sh - libera os mecanismos que exigem root.
#
# Uso: scripts/setup/habilitar_recursos_privilegiados.sh [--desfazer]
#
# Tres mecanismos do experimento nao funcionam com as permissoes padrao desta
# maquina, e cada um exige uma mudanca persistente:
#
#   1. cpuset em cgroup delegado. Sem isso, systemd-run --user -p AllowedCPUs
#      ACEITA a opcao e NAO a aplica, em silencio. O projeto contorna com
#      taskset, mas delegar o controlador permite comparar as duas formas de
#      fixacao, o que rende uma secao a mais no artigo.
#
#   2. SCHED_FIFO. RLIMIT_RTPRIO esta em zero, entao o perfil de prioridade so
#      consegue rebaixar a carga, nunca promover o servidor. Promover o
#      servidor a tempo real e justamente o caso interessante para latencia.
#
#   3. Contadores de hardware. perf_event_paranoid=2 impede medir migracoes de
#      CPU e trocas de contexto com perf.
#
# As mudancas ficam em arquivos separados, com nome do projeto, e --desfazer
# remove todas. Exige nova sessao de login para valerem.
# ============================================================================
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../lib/comum.sh"

USUARIO="${SUDO_USER:-$(id -un)}"
DROPIN_DELEGACAO="/etc/systemd/system/user@.service.d/50-projeto-so-delegacao.conf"
LIMITES_RT="/etc/security/limits.d/50-projeto-so-rtprio.conf"
SYSCTL_PERF="/etc/sysctl.d/50-projeto-so-perf.conf"

desfazer() {
  secao "Removendo as liberacoes"
  sudo rm -fv "$DROPIN_DELEGACAO" "$LIMITES_RT" "$SYSCTL_PERF"
  sudo systemctl daemon-reload
  sudo sysctl -p /etc/sysctl.d/*.conf >/dev/null 2>&1 || true
  log_ok "removido. Reinicie a sessao para que volte ao padrao."
  exit 0
}
[[ "${1:-}" == "--desfazer" ]] && desfazer

secao "Liberando recursos privilegiados para o experimento"
log_aviso "estas mudancas sao persistentes e afetam o sistema todo"
log_info  "para reverter: $0 --desfazer"
echo

# --- 1. delegacao do controlador cpuset ------------------------------------
sudo mkdir -p "$(dirname "$DROPIN_DELEGACAO")"
sudo tee "$DROPIN_DELEGACAO" >/dev/null <<'EOF'
# Projeto Final de Sistemas Operacionais - delegacao de cgroup v2.
# Acrescenta cpuset aos controladores delegados ao gerenciador de sessao do
# usuario, para que systemd-run --user -p AllowedCPUs aplique de fato.
[Service]
Delegate=cpu cpuset io memory pids
EOF
log_ok "delegacao de cgroup escrita em $DROPIN_DELEGACAO"

# --- 2. prioridade de tempo real -------------------------------------------
sudo tee "$LIMITES_RT" >/dev/null <<EOF
# Projeto Final de Sistemas Operacionais - prioridade de tempo real.
# Permite ao usuario promover o servidor de Cloud Gaming a SCHED_FIFO, para
# medir o efeito da politica de escalonamento sobre a latencia de quadro.
$USUARIO  -  rtprio  95
$USUARIO  -  nice    -20
EOF
log_ok "limites de tempo real escritos em $LIMITES_RT (usuario: $USUARIO)"

# --- 3. contadores de desempenho -------------------------------------------
sudo tee "$SYSCTL_PERF" >/dev/null <<'EOF'
# Projeto Final de Sistemas Operacionais - contadores de desempenho.
# perf_event_paranoid=1 permite medir eventos do proprio processo sem root.
# sched_schedstats=1 e o que faz /proc/<pid>/schedstat contabilizar o tempo de
# espera na runqueue, a metrica central da explicacao do artigo.
kernel.perf_event_paranoid = 1
kernel.sched_schedstats = 1
EOF
sudo sysctl -q -p "$SYSCTL_PERF"
log_ok "contadores liberados e schedstats ligado"

sudo systemctl daemon-reload

secao "Proximos passos"
cat <<'EOF'
  1. Encerre a sessao grafica e entre de novo, ou reinicie a maquina.
     Os limites de tempo real so valem para sessoes iniciadas depois da
     mudanca, e a delegacao de cpuset so vale apos o gerenciador de sessao
     do usuario ser reiniciado.

  2. Confirme com:  make capacidades

     O esperado e ver "sim" em cgroup cpuset e em SCHED_FIFO.

  3. Antes de cada coleta:  make fixar-host
EOF
