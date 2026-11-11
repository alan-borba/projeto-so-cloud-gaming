#!/usr/bin/env bash
# ============================================================================
# coleta.sh - orquestra, a partir do hospedeiro, uma rodada dentro da VM.
#
# Uso (no hospedeiro, na raiz do repositorio):
#   scripts/vm/coleta.sh --config config/experimento.yaml --rotulo definitiva
#                        [--apenas FILTRO] [--tentativas 5] [--extras 3]
#
# O que faz, em ordem:
#   1. confere o hospedeiro: governador performance, turbo desligado, na
#      tomada e com disco livre; grava hospedeiro-inicio.json;
#   2. porteiro de temporizacao: mede o atraso de despertar nas vCPUs 0-3
#      (scripts/vm/medir_despertar.py). A primeira tentativa usa a sessao
#      atual, se a VM ja estiver ligada; as seguintes desligam e religam a VM.
#      Aprova com p99 abaixo de 2 ms. Depois de --tentativas reprovacoes,
#      aceita a primeira sessao com p99 menor ou igual ao melhor ja visto,
#      ate --extras tentativas a mais, e segue com a ultima se nenhuma
#      melhorar. Tudo fica em porteiro.csv;
#   3. confere que o repositorio da VM esta no mesmo commit deste;
#   4. inicia o amostrador do hospedeiro (amostrar_hospedeiro.sh) nos nucleos
#      de eficiencia;
#   5. roda scripts/executar_experimento.sh dentro de um tmux na VM e espera
#      a rodada terminar;
#   6. encerra o amostrador, grava hospedeiro-fim.json, traz a rodada para
#      data/raw/<RUN_ID>/ e guarda os registros do hospedeiro em
#      data/raw/<RUN_ID>/hospedeiro/.
#
# Roda sob systemd-inhibit, para o notebook nao suspender no meio da rodada.
# ============================================================================
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../lib/comum.sh"

if [[ -z "${COLETA_INIBIDA:-}" ]] && tem_comando systemd-inhibit; then
  export COLETA_INIBIDA=1
  exec systemd-inhibit --what=sleep:idle:handle-lid-switch --who="coleta.sh" \
    --why="coleta do experimento em andamento" --mode=block "$0" "$@"
fi

config="config/experimento.yaml"; rotulo=""; filtro=""
tentativas=5; extras=3; limite_p99=2.0
CPUS_AMOSTRADOR="${CPUS_AMOSTRADOR:-12-15}"
while (( $# )); do
  case "$1" in
    --config)     config="$2"; shift 2 ;;
    --rotulo)     rotulo="$2"; shift 2 ;;
    --apenas)     filtro="$2"; shift 2 ;;
    --tentativas) tentativas="$2"; shift 2 ;;
    --extras)     extras="$2"; shift 2 ;;
    -h|--ajuda)   sed -n '2,30p' "$0"; exit 0 ;;
    *) morrer "opcao desconhecida: $1" ;;
  esac
done
[[ -n "$rotulo" ]] || rotulo="$(basename "$config" .yaml)"
[[ -f "$RAIZ_PROJETO/$config" ]] || morrer "configuracao nao encontrada: $config"

VM="$RAIZ_PROJETO/scripts/vm/vm.sh"
VM_NOME="${VM_NOME:-projeto-so-fedora43}"
# Sem ARQUIVO_LOG: as sondagens (test -f, cat) falham de proposito enquanto a
# rodada nao termina, e o trap de erro do vm.sh encheria o log com isso.
no_vm() { ARQUIVO_LOG='' "$VM" ssh "$@"; }
# Captura a saida inteira antes de procurar: com pipefail, um `| grep -q`
# fecha o pipe cedo e o SIGPIPE do VBoxManage vira falso negativo.
vm_ligada_agora() {
  local info
  info="$(VBoxManage showvminfo "$VM_NOME" --machinereadable 2>/dev/null || true)"
  [[ "$info" == *'VMState="running"'* ]]
}

DIR_H="$RAIZ_PROJETO/data/hospedeiro/$(date +%Y%m%d-%H%M%S)__$rotulo"
mkdir -p "$DIR_H"
ARQUIVO_LOG="$DIR_H/orquestrador.log"
export ARQUIVO_LOG

# ---------------------------------------------------------------------------
estado_hospedeiro() {
  local fase="$1" saida="$2" pid_vm afin=""
  pid_vm="$(pgrep -f "VBoxHeadless.*--startvm $VM_NOME" | head -1 || true)"
  [[ -n "$pid_vm" ]] && afin="$(taskset -pc "$pid_vm" 2>/dev/null | sed 's/.*: //')"
  local timers="" t
  for t in dnf-makecache.timer fstrim.timer plocate-updatedb.timer logrotate.timer unbound-anchor.timer raid-check.timer packagekit.service; do
    timers="${timers:+$timers;}$t=$(systemctl is-active "$t" 2>/dev/null || true)"
  done
  jq -n \
    --arg fase "$fase" --arg quando "$(date -Is)" --arg kernel "$(uname -r)" \
    --arg governadores "$(cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor 2>/dev/null | sort | uniq -c | awk '{printf "%s%s x%s", (NR>1?", ":""), $2, $1}')" \
    --arg no_turbo "$(cat /sys/devices/system/cpu/intel_pstate/no_turbo 2>/dev/null || echo na)" \
    --arg smt "$(cat /sys/devices/system/cpu/smt/control 2>/dev/null || echo na)" \
    --arg tomada "$(cat /sys/class/power_supply/AC/online 2>/dev/null || echo na)" \
    --arg virtualbox "$(VBoxManage --version 2>/dev/null)" \
    --arg pid_vm "${pid_vm:-}" --arg afinidade_vm "$afin" \
    --arg temp "$(awk '{printf "%.1f", $1/1000}' "$(grep -l '^Package' /sys/class/hwmon/hwmon*/temp*_label 2>/dev/null | head -1 | sed 's/_label$/_input/')" 2>/dev/null)" \
    --arg carga "$(cut -d' ' -f1-3 /proc/loadavg)" --arg servicos "$timers" \
    '{fase:$fase, quando:$quando, kernel:$kernel, governadores:$governadores,
      no_turbo:$no_turbo, smt:$smt, na_tomada:$tomada, virtualbox:$virtualbox,
      vm:{pid:$pid_vm, afinidade:$afinidade_vm}, temperatura_pacote_c:$temp,
      carga_1_5_15:$carga, servicos:$servicos}' > "$saida"
}

# ---------------------------------------------------------------------------
secao "Coleta '$rotulo' ($config)"

gov="$(cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor 2>/dev/null | sort -u | tr '\n' ' ')"
[[ "$gov" == "performance " ]] || morrer "governador do hospedeiro: '$gov'; rode antes: sudo -E scripts/env/fixar_host.sh"
[[ "$(cat /sys/devices/system/cpu/intel_pstate/no_turbo 2>/dev/null)" == "1" ]] || morrer "turbo ligado; rode antes: sudo -E scripts/env/fixar_host.sh"
[[ "$(cat /sys/class/power_supply/AC/online 2>/dev/null || echo 1)" == "1" ]] || morrer "o notebook esta na bateria; ligue na tomada"
livre="$(espaco_livre_mib "$RAIZ_PROJETO")"
(( livre > 1024 )) || morrer "pouco espaco livre no hospedeiro: ${livre} MiB"
log_ok "hospedeiro: governador performance, turbo desligado, na tomada, ${livre} MiB livres"

# --- porteiro de temporizacao ----------------------------------------------
echo "tentativa,quando,religou,p99_max_ms,aprovada" > "$DIR_H/porteiro.csv"
medir_sessao() {
  local saida
  saida="$(no_vm "cd ~/projeto-so && python3 scripts/vm/medir_despertar.py --cpus 0,1,2,3 --limite-p99-ms $limite_p99" 2>/dev/null || true)"
  printf '%s\n' "$saida" >> "$DIR_H/porteiro-detalhe.txt"
  awk -F, 'NR>1 && $5 ~ /^[0-9.]+$/ { if ($5 > m) m = $5; n++ } END { if (n) printf "%.3f", m; else print "nan" }' <<< "$saida"
}

melhor="inf"; aprovada=0; tentativa=0; sinalizada=0
while :; do
  tentativa=$(( tentativa + 1 ))
  religou=0
  if (( tentativa > 1 )) || ! vm_ligada_agora; then
    log_info "porteiro: tentativa $tentativa, religando a VM"
    "$VM" parar >/dev/null 2>&1 || true
    "$VM" iniciar >>"$ARQUIVO_LOG" 2>&1 || morrer "a VM nao subiu; veja $ARQUIVO_LOG"
    religou=1
    sleep 20   # deixa o boot assentar antes de medir
  fi
  p99="$(medir_sessao)"
  ok=0
  [[ "$p99" != "nan" ]] && awk -v p="$p99" -v l="$limite_p99" 'BEGIN{exit !(p < l)}' && ok=1
  echo "$tentativa,$(date -Is),$religou,$p99,$ok" >> "$DIR_H/porteiro.csv"
  if (( ok )); then
    log_ok "porteiro aprovado na tentativa $tentativa: p99 maximo de $p99 ms"
    aprovada=1; break
  fi
  log_aviso "porteiro reprovado na tentativa $tentativa: p99 maximo de $p99 ms"
  if (( tentativa > tentativas )); then
    if [[ "$p99" != "nan" ]] && awk -v p="$p99" -v m="$melhor" 'BEGIN{exit !(m=="inf" || p <= m)}'; then
      log_aviso "seguindo com esta sessao (p99 $p99 ms, nao pior que o melhor visto); execucoes serao sinalizadas"
      sinalizada=1; break
    fi
    if (( tentativa >= tentativas + extras )); then
      log_aviso "seguindo com a ultima sessao (p99 $p99 ms) depois de $tentativa tentativas; execucoes serao sinalizadas"
      sinalizada=1; break
    fi
  fi
  [[ "$p99" != "nan" ]] && melhor="$(awk -v p="$p99" -v m="$melhor" 'BEGIN{ if (m=="inf" || p < m) print p; else print m }')"
done

"$VM" afinidade >>"$ARQUIVO_LOG" 2>&1 || true
estado_hospedeiro inicio "$DIR_H/hospedeiro-inicio.json"

# --- repositorio da VM no mesmo commit --------------------------------------
commit_aqui="$(git -C "$RAIZ_PROJETO" rev-parse HEAD)"
commit_vm="$(no_vm "git -C ~/projeto-so rev-parse HEAD" 2>/dev/null || true)"
[[ "$commit_aqui" == "$commit_vm" ]] || morrer "a VM esta no commit ${commit_vm:-?}, o hospedeiro em $commit_aqui; sincronize antes"
no_vm "test -x ~/projeto-so/scripts/workload/bin/cgserver" || morrer "cgserver nao compilado na VM; rode make setup la"
log_ok "VM no commit ${commit_aqui:0:7}"

# --- amostrador do hospedeiro ----------------------------------------------
setsid taskset -c "$CPUS_AMOSTRADOR" nice -n 10 \
  "$RAIZ_PROJETO/scripts/vm/amostrar_hospedeiro.sh" --saida-dir "$DIR_H" --vm "$VM_NOME" \
  > /dev/null 2>&1 < /dev/null &
PID_AMOSTRADOR=$!
ao_sair '[[ -n "${PID_AMOSTRADOR:-}" ]] && kill -TERM "$PID_AMOSTRADOR" 2>/dev/null || true'
log_info "amostrador do hospedeiro ativo (pid $PID_AMOSTRADOR, CPUs $CPUS_AMOSTRADOR)"

# --- rodada na VM ----------------------------------------------------------
sessao="coleta-$rotulo"
anterior="$(no_vm "cat ~/projeto-so/data/raw/.ultima-rodada 2>/dev/null" || true)"
cmd="cd ~/projeto-so && scripts/executar_experimento.sh --config $config --rotulo $rotulo"
[[ -n "$filtro" ]] && cmd="$cmd --apenas '$filtro'"
no_vm "rm -f ~/$sessao.rc; tmux kill-session -t $sessao 2>/dev/null; tmux new-session -d -s $sessao \"$cmd > ~/$sessao.log 2>&1; echo \\\$? > ~/$sessao.rc\"" \
  || morrer "nao foi possivel iniciar a rodada na VM"
log_info "rodada iniciada na VM (tmux $sessao, log ~/$sessao.log)"

RUN_ID=""
for _ in $(seq 1 60); do
  atual="$(no_vm "cat ~/projeto-so/data/raw/.ultima-rodada 2>/dev/null" || true)"
  if [[ -n "$atual" && "$atual" != "$anterior" ]]; then RUN_ID="$atual"; break; fi
  no_vm "test -f ~/$sessao.rc" 2>/dev/null && break
  sleep 2
done
[[ -n "$RUN_ID" ]] || { no_vm "tail -20 ~/$sessao.log" || true; morrer "a rodada nao criou diretorio"; }
echo "$RUN_ID" > "$DIR_H/run_id"
log_ok "rodada $RUN_ID"

t0="$(date +%s)"; ultimo_relato=0
while ! no_vm "test -f ~/$sessao.rc" 2>/dev/null; do
  if ! vm_ligada_agora; then
    morrer "a VM desligou durante a rodada"
  fi
  agora="$(date +%s)"
  if (( agora - ultimo_relato >= 600 )); then
    feitas="$(no_vm "tail -n +2 ~/projeto-so/data/raw/$RUN_ID/resumo.csv 2>/dev/null | wc -l" || echo '?')"
    log_info "em andamento: $feitas linhas em resumo.csv, $(( (agora - t0) / 60 )) min"
    ultimo_relato="$agora"
  fi
  sleep 60
done
rc="$(no_vm "cat ~/$sessao.rc" 2>/dev/null || echo 1)"
log_info "rodada terminou com status $rc depois de $(( ($(date +%s) - t0) / 60 )) min"

# --- encerramento ----------------------------------------------------------
kill -TERM "$PID_AMOSTRADOR" 2>/dev/null || true
wait "$PID_AMOSTRADOR" 2>/dev/null || true
PID_AMOSTRADOR=""
estado_hospedeiro fim "$DIR_H/hospedeiro-fim.json"
jq -n --argjson aprovada "$aprovada" --argjson sinalizada "$sinalizada" --argjson tentativas "$tentativa" \
  --arg rodada "$RUN_ID" --arg status "$rc" \
  '{rodada:$rodada, porteiro:{aprovado:($aprovada==1), sessao_sinalizada:($sinalizada==1), tentativas:$tentativas}, status_driver:$status}' \
  > "$DIR_H/coleta.json"

"$VM" trazer "data/raw/$RUN_ID" >>"$ARQUIVO_LOG" 2>&1 || morrer "falha ao trazer data/raw/$RUN_ID da VM"
no_vm "cat ~/$sessao.log" > "$DIR_H/driver.log" 2>/dev/null || true
mkdir -p "$RAIZ_PROJETO/data/raw/$RUN_ID/hospedeiro"
cp -a "$DIR_H/." "$RAIZ_PROJETO/data/raw/$RUN_ID/hospedeiro/"
echo "$RUN_ID" > "$RAIZ_PROJETO/data/raw/.ultima-rodada"
log_ok "rodada trazida para data/raw/$RUN_ID (registros do hospedeiro em hospedeiro/)"
exit "$rc"
