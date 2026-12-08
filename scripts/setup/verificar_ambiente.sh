#!/usr/bin/env bash
# ============================================================================
# verificar_ambiente.sh - porteiro do experimento.
#
# Uso: verificar_ambiente.sh [--config ARQ] [--estrito]
#
# Nao e um relatorio de diagnostico: e uma condicao de entrada. O driver o
# chama antes de qualquer coleta e recusa a rodada se algo essencial falta.
#
# Duas severidades:
#   ERRO  bloqueia a coleta, porque os dados sairiam invalidos ou incompletos;
#   AVISO nao bloqueia, mas precisa constar nas ameacas a validacao do artigo.
#
# Com --estrito, avisos tambem bloqueiam. Use assim na coleta definitiva do
# 4o Entregavel; sem a flag, no piloto e no desenvolvimento.
# ============================================================================
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../lib/comum.sh"
source "$RAIZ_PROJETO/scripts/lib/isolamento.sh"

config="$DIR_CONFIG/experimento.yaml"
estrito=0
while (( $# )); do
  case "$1" in
    --config)  config="$2"; shift 2 ;;
    --estrito) estrito=1; shift ;;
    -h|--ajuda) sed -n '2,20p' "$0"; exit 0 ;;
    *) shift ;;
  esac
done

ESPACO_MINIMO_MIB="${ESPACO_MINIMO_MIB:-2048}"
TEMP_LIMITE_C="${TEMP_LIMITE_C:-95}"
RUIDO_MAXIMO_PCT="${RUIDO_MAXIMO_PCT:-15}"

erros=0; avisos=0

ok()    { printf '  \033[32m[ ok   ]\033[0m %-34s %s\n' "$1" "${2:-}"; }
aviso() { printf '  \033[33m[aviso ]\033[0m %-34s %s\n' "$1" "${2:-}"; avisos=$(( avisos + 1 )); }
erro()  { printf '  \033[31m[ERRO  ]\033[0m %-34s %s\n' "$1" "${2:-}"; erros=$(( erros + 1 )); }

secao "Verificacao do ambiente"

# ---------------------------------------------------------------------------
printf '\nFerramentas\n'
faltando=()
for c in bash gcc make jq taskset awk sed; do tem_comando "$c" || faltando+=("$c"); done
if (( ${#faltando[@]} )); then
  erro "comandos obrigatorios" "ausentes: ${faltando[*]} -> scripts/setup/instalar_dependencias.sh"
else
  ok "comandos obrigatorios" "bash ${BASH_VERSINFO[0]}.${BASH_VERSINFO[1]}, gcc, make, jq, taskset"
fi

opcionais_ausentes=()
for c in stress-ng pidstat mpstat perf ffmpeg; do tem_comando "$c" || opcionais_ausentes+=("$c"); done
if (( ${#opcionais_ausentes[@]} )); then
  aviso "ferramentas opcionais" "ausentes: ${opcionais_ausentes[*]}"
else
  ok "ferramentas opcionais" "todas presentes"
fi

if [[ -x "$DIR_BIN/cgserver" && -x "$DIR_BIN/cgclient" ]]; then
  ok "workload compilado" "cgserver e cgclient em scripts/workload/bin"
else
  erro "workload compilado" "faltando; rode make setup"
fi

PY="$(python_projeto)"
if "$PY" -c "import yaml, pandas, numpy, scipy, matplotlib" 2>/dev/null; then
  ok "ambiente Python" "$("$PY" -V 2>&1) com as dependencias de analise"
else
  erro "ambiente Python" "dependencias ausentes; rode make setup"
fi

# ---------------------------------------------------------------------------
printf '\nKernel e mecanismos\n'
if [[ "$(stat -fc %T /sys/fs/cgroup 2>/dev/null)" == "cgroup2fs" ]]; then
  ok "cgroup" "v2 unificado"
else
  erro "cgroup" "v2 e obrigatorio para os perfis cpu_max e cpu_weight"
fi

if [[ -r /proc/pressure/cpu ]]; then
  ok "PSI" "/proc/pressure disponivel"
else
  erro "PSI" "kernel sem PSI; as metricas de pressao do roteiro ficam de fora"
fi

if [[ -r /proc/self/schedstat ]] && read -r sched_exec sched_espera _ < /proc/self/schedstat \
   && [[ "$sched_exec" =~ ^[0-9]+$ && "$sched_espera" =~ ^[0-9]+$ ]]; then
  ok "schedstat por tarefa" "campos de CPU e espera disponiveis; progressao sera validada no piloto"
else
  erro "schedstat por tarefa" "/proc/self/schedstat sem os campos exigidos (CONFIG_SCHED_INFO)"
fi

detectar_capacidades
mitig_ok=(); mitig_nao=()
[[ "$CAP_TASKSET"    == sim ]] && mitig_ok+=(afinidade isolamento) || mitig_nao+=(afinidade isolamento)
[[ "$CAP_CPU_QUOTA"  == sim ]] && mitig_ok+=(cpu_max cpu_max_10ms) || mitig_nao+=(cpu_max cpu_max_10ms)
[[ "$CAP_CPU_WEIGHT" == sim ]] && mitig_ok+=(cpu_weight) || mitig_nao+=(cpu_weight)
if (( ${#mitig_nao[@]} )); then
  erro "mecanismos de mitigacao" "indisponiveis: ${mitig_nao[*]}"
else
  ok "mecanismos de mitigacao" "${mitig_ok[*]}"
fi

if [[ "$CAP_RT" == sim ]]; then
  ok "prioridade de tempo real" "SCHED_FIFO permitido"
else
  aviso "prioridade de tempo real" "negada; o perfil prioridade so rebaixa a carga. $MOTIVO_RT"
fi

# ---------------------------------------------------------------------------
printf '\nEstabilidade da medicao\n'
gov="$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null || echo na)"
if [[ "$gov" == "performance" || "$gov" == "userspace" ]]; then
  ok "governor de frequencia" "$gov"
else
  aviso "governor de frequencia" "$gov; a frequencia vai variar com a carga. Rode sudo -E scripts/env/fixar_host.sh"
fi

no_turbo="$(cat /sys/devices/system/cpu/intel_pstate/no_turbo 2>/dev/null || echo na)"
if [[ "$no_turbo" == "1" ]]; then
  ok "turbo" "desligado"
elif [[ "$no_turbo" == "0" ]]; then
  aviso "turbo" "ligado; a frequencia depende da temperatura e a cauda do frame time fica ruidosa"
else
  aviso "turbo" "sem interface de controle nesta maquina"
fi

# O "true" final importa: sem sensor (dentro da VM), o laco termina com o
# status 1 do ultimo teste e, sob set -e, derrubaria o verificador.
temp="$(for z in /sys/class/thermal/thermal_zone*; do
          [[ "$(cat "$z/type" 2>/dev/null)" == x86_pkg_temp ]] && { read -r t < "$z/temp"; echo $(( t / 1000 )); break; }
        done; true)"
temp="${temp:-0}"
if (( temp == 0 )); then
  aviso "temperatura do pacote" "sensor x86_pkg_temp nao encontrado"
elif (( temp < TEMP_LIMITE_C )); then
  ok "temperatura do pacote" "${temp}C"
else
  aviso "temperatura do pacote" "${temp}C, acima de ${TEMP_LIMITE_C}C; ha risco de throttling durante a coleta"
fi

# Ruido de fundo: um processo alheio consumindo CPU entra na medida como se
# fosse carga do experimento. Vale conferir antes, nao depois.
# O separador decimal do ps segue o locale (110,0 em pt_BR), entao a parte
# inteira e extraida por awk em vez de expansao de parametro.
maior="$(ps -eo pcpu=,comm= --sort=-pcpu 2>/dev/null | head -1 || true)"
maior_pct="$(printf '%s' "$maior" | awk '{gsub(/,/,".",$1); printf "%d", $1+0}')"
maior_nome="$(printf '%s' "$maior" | awk '{print $2}')"
if [[ -z "$maior_pct" ]] || (( maior_pct < RUIDO_MAXIMO_PCT )); then
  ok "ruido de fundo" "maior consumidor: ${maior_nome:-nenhum} (${maior_pct:-0}%)"
else
  aviso "ruido de fundo" "$maior_nome usando ${maior_pct}% de CPU; feche antes de coletar"
fi

if [[ "$(systemd-detect-virt 2>/dev/null)" != "none" ]]; then
  aviso "virtualizacao" "$(systemd-detect-virt); o hipervisor adiciona uma camada de escalonamento, registre isso"
else
  ok "virtualizacao" "execucao em hardware nativo"
fi

# ---------------------------------------------------------------------------
printf '\nRecursos\n'
livre="$(espaco_livre_mib "$RAIZ_PROJETO")"
if (( livre >= ESPACO_MINIMO_MIB )); then
  ok "espaco em disco" "${livre} MiB livres"
else
  erro "espaco em disco" "${livre} MiB livres, minimo ${ESPACO_MINIMO_MIB} MiB. Libere espaco antes de coletar"
fi

particao="$(cpus_sem_smt "$(cpus_desempenho)")"
n_particao="$(contar_cpus "$particao")"
if (( n_particao >= 2 )); then
  ok "nucleos disponiveis" "$n_particao nucleos fisicos de alto desempenho: $particao"
else
  erro "nucleos disponiveis" "so $n_particao; o desenho precisa de ao menos 2"
fi

swap_usado="$(awk '/^SwapTotal:/{t=$2} /^SwapFree:/{f=$2} END{print (t-f)/1024}' /proc/meminfo)"
swap_usado="${swap_usado%%.*}"
if (( swap_usado < 512 )); then
  ok "swap em uso" "${swap_usado} MiB"
else
  aviso "swap em uso" "${swap_usado} MiB ja em swap; com zram isso consome CPU e entra na medida"
fi

if [[ -f "$config" ]]; then
  ok "desenho experimental" "$(basename "$config")"
else
  erro "desenho experimental" "$config nao encontrado"
fi

# ---------------------------------------------------------------------------
printf '\n'
if (( erros > 0 )); then
  log_erro "$erros erro(s) e $avisos aviso(s): a coleta esta bloqueada"
  exit 1
fi
if (( avisos > 0 && estrito == 1 )); then
  log_erro "$avisos aviso(s) em modo estrito: a coleta esta bloqueada"
  exit 1
fi
if (( avisos > 0 )); then
  log_aviso "$avisos aviso(s); a coleta pode seguir, mas registre-os nas ameacas a validacao"
else
  log_ok "ambiente apto para coleta"
fi
exit 0
