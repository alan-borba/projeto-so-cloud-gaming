#!/usr/bin/env bash
# ============================================================================
# validar_convidado.sh - confere, dentro da VM, se cada mecanismo que o
# experimento usa funciona de fato.
#
# Uso (no convidado, a partir da raiz do repositorio):
#   scripts/vm/validar_convidado.sh [--saida DIR] [--rotulo TXT]
#
# Grava validacao.json e validacao.md em DIR (padrao:
# data/validacao-vm/<data>__<rotulo>/). Sai com codigo 1 se algum item
# critico falhar.
#
# Nao basta perguntar ao sistema se um recurso existe: cada item EXERCITA o
# mecanismo e le de volta o efeito. E a licao da armadilha do cpuset, em que
# o systemd aceita AllowedCPUs e nao o aplica, sem erro. Exemplos:
#
#   - espera na fila: dois lacos na mesma CPU e a leitura do segundo campo de
#     /proc/<pid>/schedstat de cada um;
#   - cpu.max: quatro lacos num unico escopo com cota de 200% e a leitura de
#     cpu.max, cgroup.procs, nr_throttled e do uso efetivo de CPU;
#   - cpu.weight: dois lacos na mesma CPU, com pesos 10000 e 1, e a parcela de
#     CPU que cada um recebeu.
# ============================================================================
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../lib/comum.sh"

saida=""; rotulo="$(hostname -s)"
while (( $# )); do
  case "$1" in
    --saida)  saida="$2"; shift 2 ;;
    --rotulo) rotulo="$2"; shift 2 ;;
    -h|--ajuda) sed -n '2,24p' "$0"; exit 0 ;;
    *) morrer "opcao desconhecida: $1" ;;
  esac
done
[[ -n "$saida" ]] || saida="$DIR_DADOS/validacao-vm/$(date +%Y%m%d-%H%M%S)__${rotulo}"
mkdir -p "$saida"
exigir_comando jq taskset systemd-run chrt

ITENS="$saida/.itens.jsonl"; : > "$ITENS"
TMP="$(mktemp -d)"; ao_sair "rm -rf '$TMP'"

# registrar ID CRITICO RESULTADO DESCRICAO EVIDENCIA
registrar() {
  local id="$1" critico="$2" resultado="$3" descricao="$4" evidencia="$5"
  jq -cn --arg id "$id" --argjson critico "$critico" --arg resultado "$resultado" \
         --arg descricao "$descricao" --arg evidencia "$evidencia" \
     '{id:$id, critico:$critico, resultado:$resultado, descricao:$descricao, evidencia:$evidencia}' >> "$ITENS"
  local cor="log_ok"
  [[ "$resultado" == "nao" ]] && cor="log_erro"
  [[ "$resultado" == "nao" && "$critico" == "false" ]] && cor="log_aviso"
  "$cor" "$(printf '%-22s %-4s %s' "$id" "$resultado" "$evidencia")"
}

# Numero com virgula decimal, para o texto que vai ao artigo. Os testes
# continuam comparando o valor com ponto.
virgula() { printf '%s' "$1" | tr . ,; }

# Caminho do cgroup do proprio processo, para usar dentro dos testes.
CGSELF='/sys/fs/cgroup$(cut -d: -f3 /proc/self/cgroup)'

# ---------------------------------------------------------------------------
secao "Identificacao do convidado"
registrar sistema false info "Sistema do convidado" \
  "$(. /etc/os-release && echo "$PRETTY_NAME"), kernel $(uname -r)"
registrar virtualizacao false info "Hipervisor visto de dentro" \
  "$(systemd-detect-virt 2>/dev/null || true); $(lscpu | sed -n 's/^Hypervisor vendor: *//p')"
registrar cpus false info "CPUs visíveis e threads por núcleo" \
  "$(nproc) CPUs; $(lscpu | sed -n 's/^Thread(s) per core: *//p') thread(s) por núcleo; $(lscpu | sed -n 's/^Model name: *//p')"
registrar relogio false info "Fonte de relógio" \
  "atual $(cat /sys/devices/system/clocksource/clocksource0/current_clocksource); disponíveis $(cat /sys/devices/system/clocksource/clocksource0/available_clocksource)"

# Globs em vez de ls | wc: sob pipefail, ls sem resultado derrubaria o script.
shopt -s nullglob
z=(/sys/class/thermal/thermal_zone*); f=(/sys/devices/system/cpu/cpu0/cpufreq/*)
zonas="${#z[@]}"; freq="${#f[@]}"
shopt -u nullglob
registrar temperatura_freq false info "Temperatura e frequência visíveis no convidado" \
  "$zonas zona(s) térmica(s), $freq arquivo(s) de cpufreq; sem eles, temperatura e frequência só podem ser lidas no hospedeiro"

# ---------------------------------------------------------------------------
secao "cgroup v2 e PSI"
tipo_fs="$(stat -fc %T /sys/fs/cgroup)"
[[ "$tipo_fs" == "cgroup2fs" ]] && r=sim || r=nao
registrar cgroup_v2 true "$r" "cgroup v2 montado em /sys/fs/cgroup" "tipo $tipo_fs"

cg_usuario="/sys/fs/cgroup/user.slice/user-$(id -u).slice/user@$(id -u).service"
ctl="$(cat "$cg_usuario/cgroup.controllers" 2>/dev/null || echo "")"
r=sim
for c in cpu cpuset; do [[ " $ctl " == *" $c "* ]] || r=nao; done
registrar controladores true "$r" "Controladores cpu e cpuset delegados ao usuário" "user@$(id -u).service: ${ctl:-nenhum}"

if read -r linha_psi < /proc/pressure/cpu 2>/dev/null; then r=sim; else r=nao; linha_psi="ausente"; fi
registrar psi true "$r" "PSI de CPU disponível" "$linha_psi"

# ---------------------------------------------------------------------------
secao "Escalonador e prioridade"
# Dois lacos de 2 s na mesma CPU: cada um passa cerca de metade do tempo
# pronto e esperando. O segundo campo de schedstat, em ns, deve crescer.
for i in 1 2; do
  taskset -c 1 bash -c 'fim=$(( SECONDS + 2 )); while (( SECONDS < fim )); do :; done; cat /proc/$$/schedstat' \
    > "$TMP/schedstat.$i" &
done
wait
esperas="$(awk '{printf "%s%.0f", (NR>1?" e ":""), $2/1e6}' "$TMP"/schedstat.*)"
min_espera="$(awk 'BEGIN{m=-1} {if (m<0 || $2<m) m=$2} END{print m+0}' "$TMP"/schedstat.*)"
(( min_espera > 0 )) && r=sim || r=nao
registrar schedstat_espera true "$r" "Espera na fila em /proc/<pid>/schedstat" \
  "kernel.sched_schedstats=$(cat /proc/sys/kernel/sched_schedstats); dois laços na CPU 1 esperaram $esperas ms"

if chrt -f 20 true 2>/dev/null; then r=sim; ev="chrt -f 20 aceito (RLIMIT_RTPRIO=$(ulimit -r))"; else r=nao; ev="negado; RLIMIT_RTPRIO=$(ulimit -r)"; fi
registrar sched_fifo true "$r" "SCHED_FIFO para o servidor (perfil prioridade)" "$ev"

n_eff="$(nice -n -5 nice 2>/dev/null || echo erro)"
[[ "$n_eff" == "-5" ]] && r=sim || r=nao
registrar nice_negativo false "$r" "nice negativo sem sudo" "nice efetivo pedido -5, obtido $n_eff"

# ---------------------------------------------------------------------------
secao "Afinidade e cpuset"
af="$(taskset -c 2 grep Cpus_allowed_list /proc/self/status | awk '{print $2}')"
[[ "$af" == "2" ]] && r=sim || r=nao
registrar afinidade_taskset true "$r" "Afinidade por taskset (afinidade e isolamento)" "pedido 2, obtido $af"

cs="$(systemd-run --user --scope --quiet -p AllowedCPUs=3 -- grep Cpus_allowed_list /proc/self/status 2>&1 | awk '{print $2}')"
[[ "$cs" == "3" ]] && r=sim || r=nao
registrar cpuset_systemd false "$r" "AllowedCPUs do systemd aplicado de fato" "pedido 3, obtido ${cs:-erro}"

# ---------------------------------------------------------------------------
secao "cgroup: cota e peso"
# Quatro lacos num unico escopo, com a particao inteira (0-3) disponivel e
# cota de 200%: sem a cota usariam 4 CPUs; com ela, 2.
cat > "$TMP/cota.sh" <<EOF
cg=$CGSELF
for i in 1 2 3 4; do ( while :; do :; done ) & done
u0=\$(awk '/^usage_usec/{print \$2}' \$cg/cpu.stat); t0=\$(date +%s%N)
sleep 3
u1=\$(awk '/^usage_usec/{print \$2}' \$cg/cpu.stat); t1=\$(date +%s%N)
echo "cpumax=\$(cat \$cg/cpu.max)"
echo "procs=\$(wc -l < \$cg/cgroup.procs)"
echo "nr_throttled=\$(awk '/^nr_throttled/{print \$2}' \$cg/cpu.stat)"
echo "uso_cpus=\$(awk -v u=\$(( u1 - u0 )) -v t=\$(( (t1 - t0) / 1000 )) 'BEGIN{printf "%.2f", u/t}')"
kill \$(jobs -p) 2>/dev/null
EOF
systemd-run --user --scope --quiet -p CPUQuota=200% -- taskset -c 0-3 bash "$TMP/cota.sh" > "$TMP/cota.out" 2>&1 || true
cpumax="$(sed -n 's/^cpumax=//p' "$TMP/cota.out")"
procs="$(sed -n 's/^procs=//p' "$TMP/cota.out")"
thr="$(sed -n 's/^nr_throttled=//p' "$TMP/cota.out")"
uso="$(sed -n 's/^uso_cpus=//p' "$TMP/cota.out")"
# Dois itens separados de proposito. O critico e o mecanismo: a cota esta no
# grupo certo, com todos os processos, e estrangula (uso nunca acima de 2
# CPUs). O segundo e quanto da cota o grupo de fato recebeu. Em 18/10/2026 a
# VM original, com o hospedeiro parado, entregou 2,02 a 2,03 CPUs; a mesma VM
# importada do .ova, com o hospedeiro em uso leve, entregou de 0,79 a 2,03 em
# execucoes seguidas, com e sem afinidade do processo da VM. A cota estava
# sempre aplicada; o que variou foi quanto dela o grupo conseguiu usar.
r=nao
if [[ "$cpumax" == "200000 100000" ]] && (( ${procs:-0} >= 5 && ${thr:-0} > 0 )) \
   && awk -v u="${uso:-0}" 'BEGIN{exit !(u < 2.3)}'; then r=sim; fi
registrar cpu_max_agregado true "$r" "cpu.max de 200% num único grupo com 4 processos" \
  "cpu.max=${cpumax:-?}; ${procs:-?} processos no grupo; nr_throttled=${thr:-?}; uso efetivo $(virgula "${uso:-?}") CPUs de 4 disponíveis"
r=nao; awk -v u="${uso:-0}" 'BEGIN{exit !(u > 1.7 && u < 2.3)}' && r=sim
registrar cpu_max_entrega false "$r" "Cota de 200% entregue por inteiro (uso entre 1,7 e 2,3 CPUs)" \
  "uso efetivo $(virgula "${uso:-?}") CPUs; abaixo de 1,7, o grupo usou menos que a cota (na VirtualBox isso oscila entre execuções seguidas)"

w_alto="$(systemd-run --user --scope --quiet -p CPUWeight=10000 -- bash -c "cat $CGSELF/cpu.weight" 2>&1)"
w_baixo="$(systemd-run --user --scope --quiet -p CPUWeight=1 -- bash -c "cat $CGSELF/cpu.weight" 2>&1)"
[[ "$w_alto" == "10000" && "$w_baixo" == "1" ]] && r=sim || r=nao
registrar cpu_weight true "$r" "cpu.weight 10000 e 1 aplicados nos grupos" "lidos $w_alto e $w_baixo"

# Efeito do peso: dois lacos na CPU 2, em grupos de pesos 1 e 10000, e a
# parcela de CPU de cada grupo lida de fora, numa janela de 3 s.
#
# O grupo de peso 1 sobe PRIMEIRO de proposito. O systemd-run entra no seu
# escopo antes de executar o comando; se o grupo de peso 10000 ja ocupasse a
# CPU 2, o systemd-run do peso 1 ficaria faminto ali e so executaria depois
# que o outro terminasse. Foi o que a primeira versao deste teste mediu: os
# dois rodaram em sequencia, cada um com a CPU inteira.
printf '%s\n' 'cut -d: -f3 /proc/self/cgroup > "$1"' 'while :; do :; done' > "$TMP/peso.sh"
uso_de() { awk '/^usage_usec/{print $2}' "/sys/fs/cgroup$(cat "$1")/cpu.stat"; }
systemd-run --user --scope --quiet -p CPUWeight=1 -- taskset -c 2 bash "$TMP/peso.sh" "$TMP/cg.baixo" &
pid_baixo=$!
esperar_por 5 "[[ -s '$TMP/cg.baixo' ]]" || true
systemd-run --user --scope --quiet -p CPUWeight=10000 -- taskset -c 2 bash "$TMP/peso.sh" "$TMP/cg.alto" &
pid_alto=$!
esperar_por 5 "[[ -s '$TMP/cg.alto' ]]" || true
sleep 0.5
ua0="$(uso_de "$TMP/cg.alto")"; ub0="$(uso_de "$TMP/cg.baixo")"
sleep 3
ua1="$(uso_de "$TMP/cg.alto")"; ub1="$(uso_de "$TMP/cg.baixo")"
kill "$pid_alto" "$pid_baixo" 2>/dev/null || true
wait "$pid_alto" "$pid_baixo" 2>/dev/null || true
da=$(( ${ua1:-0} - ${ua0:-0} )); db=$(( ${ub1:-0} - ${ub0:-0} ))
parcela="$(awk -v a="$da" -v b="$db" 'BEGIN{ if (a+b>0) printf "%.2f", 100*a/(a+b); else print "?" }')"
r=nao; awk -v p="$parcela" 'BEGIN{exit !(p+0 > 95)}' && r=sim
registrar cpu_weight_efeito false "$r" "Parcela de CPU do grupo de peso 10000 contra o de peso 1 na mesma CPU" \
  "peso 10000 recebeu $(virgula "$parcela")% da CPU 2 em 3 s ($(( da / 1000 )) ms contra $(( db / 1000 )) ms)"

# ---------------------------------------------------------------------------
secao "Ferramentas e espaço"
if tem_comando stress-ng; then r=sim; ev="$(stress-ng --version | head -1)"; else r=nao; ev="ausente"; fi
registrar stress_ng true "$r" "Gerador de carga stress-ng" "$ev"

ev=""
for c in gcc make python3 uv jq; do
  tem_comando "$c" && ev+="$c $("$c" --version 2>&1 | head -1 | grep -oE '[0-9]+(\.[0-9]+)+' | head -1); "
done
registrar ferramentas false info "Versões das ferramentas de compilação e análise" "${ev%; }"

steal="$(awk '/^cpu /{print $9}' /proc/stat)"
registrar tempo_roubado false info "Tempo roubado acumulado desde o boot (/proc/stat)" \
  "$steal ticks; o teste com o hospedeiro ocupado está em medir_ameacas.sh"

livre="$(espaco_livre_mib "$HOME")"
(( livre >= 2048 )) && r=sim || r=nao
registrar disco true "$r" "Espaço livre para uma rodada completa (2 GiB ou mais)" "$livre MiB livres em $HOME"

# ---------------------------------------------------------------------------
jq -s --arg data "$(date -Iseconds)" --arg rotulo "$rotulo" --arg host "$(hostname)" \
   '{meta:{data:$data, rotulo:$rotulo, convidado:$host},
     resumo:{criticos:([.[]|select(.critico)]|length),
             criticos_ok:([.[]|select(.critico and .resultado=="sim")]|length)},
     itens:.}' "$ITENS" > "$saida/validacao.json"
rm -f "$ITENS"

{
  echo "# Validação do convidado"
  echo
  echo "Gerado por \`scripts/vm/validar_convidado.sh\` em $(date '+%d/%m/%Y %H:%M')."
  echo
  echo "| Item | Crítico | Resultado | Evidência |"
  echo "|---|---|---|---|"
  jq -r '.itens[] | "| \(.descricao) | \(if .critico then "sim" else "não" end) | \(.resultado) | \(.evidencia) |"' "$saida/validacao.json"
} > "$saida/validacao.md"

ok="$(jq '.resumo.criticos_ok' "$saida/validacao.json")"
tot="$(jq '.resumo.criticos' "$saida/validacao.json")"
if (( ok == tot )); then
  log_ok "itens criticos: $ok de $tot. Resultado em $saida"
else
  log_erro "itens criticos: $ok de $tot. Veja $saida/validacao.md"
  exit 1
fi
