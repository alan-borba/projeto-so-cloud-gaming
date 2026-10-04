#!/usr/bin/env bash
# ============================================================================
# comum.sh - biblioteca base de todos os scripts do projeto.
#
# Uso:  source "$(dirname "${BASH_SOURCE[0]}")/../lib/comum.sh"
#
# Fornece: modo estrito, log com carimbo de tempo, deteccao da raiz do
# projeto, geracao de identificador de execucao, verificacao de dependencias,
# fila de limpeza e cronometro monotonico.
# ============================================================================

# Evita carregar duas vezes quando um script fonte outro.
[[ -n "${_COMUM_CARREGADO:-}" ]] && return 0
_COMUM_CARREGADO=1

set -Eeuo pipefail
shopt -s inherit_errexit 2>/dev/null || true

# ---------------------------------------------------------------------------
# Raiz do projeto: sobe a partir deste arquivo ate achar a marca .raiz-projeto
# ---------------------------------------------------------------------------
_lib_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RAIZ_PROJETO="$(cd "$_lib_dir/../.." && pwd)"
export RAIZ_PROJETO

DIR_CONFIG="$RAIZ_PROJETO/config"
DIR_SCRIPTS="$RAIZ_PROJETO/scripts"
DIR_DADOS="$RAIZ_PROJETO/data"
DIR_DADOS_BRUTOS="$DIR_DADOS/raw"
DIR_DADOS_TRATADOS="$DIR_DADOS/processed"
DIR_ANALISE="$RAIZ_PROJETO/analysis"
DIR_BIN="$DIR_SCRIPTS/workload/bin"
export DIR_CONFIG DIR_SCRIPTS DIR_DADOS DIR_DADOS_BRUTOS DIR_DADOS_TRATADOS DIR_ANALISE DIR_BIN

# ---------------------------------------------------------------------------
# Log
# ---------------------------------------------------------------------------
if [[ -t 2 && "${TERM:-dumb}" != "dumb" ]]; then
  _C_RESET=$'\033[0m'; _C_VERM=$'\033[31m'; _C_AMAR=$'\033[33m'
  _C_VERD=$'\033[32m'; _C_AZUL=$'\033[34m'; _C_CINZA=$'\033[90m'
else
  _C_RESET=''; _C_VERM=''; _C_AMAR=''; _C_VERD=''; _C_AZUL=''; _C_CINZA=''
fi

# NIVEL_LOG: debug < info < aviso < erro
NIVEL_LOG="${NIVEL_LOG:-info}"
_nivel_num() {
  case "$1" in
    debug) echo 10 ;; info) echo 20 ;; aviso) echo 30 ;; erro) echo 40 ;; *) echo 20 ;;
  esac
}

# Arquivo de log opcional: se ARQUIVO_LOG estiver definido, tudo tambem vai
# para la, sem cores.
_log() {
  local nivel="$1"; shift
  local cor="$1"; shift
  (( $(_nivel_num "$nivel") < $(_nivel_num "$NIVEL_LOG") )) && return 0
  local ts linha
  ts="$(date +'%Y-%m-%dT%H:%M:%S%:z')"
  linha="$ts [$(printf '%-5s' "$nivel")] $*"
  printf '%s%s%s\n' "$cor" "$linha" "$_C_RESET" >&2
  [[ -n "${ARQUIVO_LOG:-}" ]] && printf '%s\n' "$linha" >> "$ARQUIVO_LOG"
  return 0
}

log_debug() { _log debug "$_C_CINZA" "$@"; }
log_info()  { _log info  "$_C_AZUL"  "$@"; }
log_ok()    { _log info  "$_C_VERD"  "$@"; }
log_aviso() { _log aviso "$_C_AMAR"  "$@"; }
log_erro()  { _log erro  "$_C_VERM"  "$@"; }

# Encerra com mensagem e codigo de saida.
morrer() { log_erro "$@"; exit 1; }

# Titulo de secao, para deixar a saida do driver legivel.
secao() {
  printf '%s\n%s== %s\n%s\n' "$_C_AZUL" "$_C_AZUL" "$*" "$_C_RESET" >&2
  [[ -n "${ARQUIVO_LOG:-}" ]] && printf '\n== %s\n' "$*" >> "$ARQUIVO_LOG"
  return 0
}

# ---------------------------------------------------------------------------
# Tratamento de erro: mostra comando, linha e pilha de chamadas.
# ---------------------------------------------------------------------------
_ao_falhar() {
  local codigo=$?
  local linha="${BASH_LINENO[0]:-?}"
  local comando="${BASH_COMMAND:-?}"
  log_erro "falha (codigo $codigo) em ${BASH_SOURCE[1]:-?}:$linha -> $comando"
  local i=1
  while [[ -n "${FUNCNAME[$i]:-}" ]]; do
    log_erro "  chamado de ${FUNCNAME[$i]}() em ${BASH_SOURCE[$i+1]:-?}:${BASH_LINENO[$i]:-?}"
    i=$(( i + 1 ))
  done
  return $codigo
}
trap _ao_falhar ERR

# ---------------------------------------------------------------------------
# Fila de limpeza: registre comandos que devem rodar na saida, em ordem
# inversa de registro. Garante que carga concorrente, coletores e cgroups
# nao fiquem orfaos se o script morrer no meio.
# ---------------------------------------------------------------------------
declare -a _FILA_LIMPEZA=()
ao_sair() { _FILA_LIMPEZA+=("$*"); }

_executar_limpeza() {
  local codigo=$?
  set +e
  trap - ERR
  local i
  for (( i=${#_FILA_LIMPEZA[@]}-1; i>=0; i-- )); do
    log_debug "limpeza: ${_FILA_LIMPEZA[$i]}"
    eval "${_FILA_LIMPEZA[$i]}" >/dev/null 2>&1 || true
  done
  _FILA_LIMPEZA=()
  exit $codigo
}
trap _executar_limpeza EXIT
trap 'log_aviso "interrompido pelo usuario"; exit 130' INT TERM

# Mata um pid e seus filhos sem reclamar se ja tiverem morrido.
matar_arvore() {
  local pid="${1:-}"
  [[ -z "$pid" ]] && return 0
  kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
  local n=0
  while kill -0 "$pid" 2>/dev/null && (( n < 30 )); do sleep 0.1; n=$(( n + 1 )); done
  kill -KILL -- "-$pid" 2>/dev/null || kill -KILL "$pid" 2>/dev/null || true
  return 0
}

# ---------------------------------------------------------------------------
# Dependencias
# ---------------------------------------------------------------------------
tem_comando() { command -v "$1" >/dev/null 2>&1; }

exigir_comando() {
  local faltando=()
  local c
  for c in "$@"; do tem_comando "$c" || faltando+=("$c"); done
  if (( ${#faltando[@]} > 0 )); then
    log_erro "comandos ausentes: ${faltando[*]}"
    log_erro "rode: scripts/setup/instalar_dependencias.sh"
    exit 1
  fi
}

# Igual ao anterior, mas so avisa. Para ferramentas opcionais como perf.
sugerir_comando() {
  local c
  for c in "$@"; do
    tem_comando "$c" || log_aviso "comando opcional ausente: $c (metricas correlatas ficam de fora)"
  done
  return 0
}

# ---------------------------------------------------------------------------
# Identificador de execucao
# Formato: AAAAmmdd-HHMMSS__<rotulo>__g<commit>__c<hash-config>
# O hash da configuracao amarra os dados brutos a versao exata do
# config/experimento.yaml usado, requisito de reprodutibilidade.
# ---------------------------------------------------------------------------
hash_arquivo() {
  local arq="${1:-}"
  if [[ -f "$arq" ]] && tem_comando sha256sum; then
    sha256sum "$arq" | cut -c1-8
  else
    echo "00000000"
  fi
}

commit_atual() {
  git -C "$RAIZ_PROJETO" rev-parse --short=7 HEAD 2>/dev/null || echo "nogit"
}

repo_sujo() {
  [[ -n "$(git -C "$RAIZ_PROJETO" status --porcelain 2>/dev/null)" ]]
}

gerar_run_id() {
  local rotulo="${1:-execucao}"
  local cfg="${2:-$DIR_CONFIG/experimento.yaml}"
  printf '%s__%s__g%s__c%s' \
    "$(date +'%Y%m%d-%H%M%S')" \
    "$(printf '%s' "$rotulo" | tr -c 'A-Za-z0-9._-' '-')" \
    "$(commit_atual)" \
    "$(hash_arquivo "$cfg")"
}

# ---------------------------------------------------------------------------
# Tempo
# ---------------------------------------------------------------------------
agora_ns() { date +%s%N; }

# Duracao legivel a partir de dois carimbos em nanossegundos.
duracao_humana() {
  local ns=$(( $2 - $1 ))
  awk -v ns="$ns" 'BEGIN{ s=ns/1e9; if (s<60) printf "%.1fs", s; else printf "%dm%02ds", int(s/60), int(s)%60 }'
}

# Espera ate que uma condicao seja verdadeira ou o tempo limite estoure.
esperar_por() {
  local limite_s="$1"; shift
  local fim=$(( $(date +%s) + limite_s ))
  while (( $(date +%s) < fim )); do
    if eval "$@"; then return 0; fi
    sleep 0.2
  done
  return 1
}

# ---------------------------------------------------------------------------
# Utilitarios diversos
# ---------------------------------------------------------------------------

# Le uma chave simples de YAML plano (chave: valor). Suficiente para os
# arquivos de perfil, que sao deliberadamente rasos. O experimento.yaml
# completo e lido em Python.
yaml_valor() {
  local arq="$1" chave="$2" padrao="${3:-}"
  local v
  v="$(sed -nE "s/^[[:space:]]*${chave}[[:space:]]*:[[:space:]]*(.*)$/\1/p" "$arq" 2>/dev/null \
       | head -1 | sed -E 's/[[:space:]]*#.*$//; s/^"(.*)"$/\1/; s/^'"'"'(.*)'"'"'$/\1/; s/[[:space:]]+$//')"
  [[ -z "$v" ]] && v="$padrao"
  printf '%s' "$v"
}

# Espaco livre em MiB no ponto de montagem indicado.
espaco_livre_mib() { df -BM --output=avail "${1:-$RAIZ_PROJETO}" | tail -1 | tr -dc '0-9'; }

# Interpretador Python do projeto: prefere o venv criado pelo uv.
python_projeto() {
  if [[ -x "$RAIZ_PROJETO/.venv/bin/python" ]]; then
    printf '%s' "$RAIZ_PROJETO/.venv/bin/python"
  else
    printf 'python3'
  fi
}

# Lista de CPUs de alto desempenho (P-cores), detectada pela frequencia
# maxima. Em CPUs homogeneas devolve todas. Usada para fixar o servidor em
# nucleos de mesma capacidade e remover a heterogeneidade como confundidor.
cpus_desempenho() {
  local saida
  saida="$(lscpu -e=CPU,MAXMHZ 2>/dev/null | tail -n +2)" || { echo ""; return 0; }
  [[ -z "$saida" ]] && { echo ""; return 0; }
  printf '%s\n' "$saida" | awk '
    { gsub(",", ".", $2); cpu[NR]=$1; f[NR]=$2+0; if ($2+0 > max) max=$2+0 }
    END { sep=""; for (i=1;i<=NR;i++) if (f[i] >= max-1) { printf "%s%s", sep, cpu[i]; sep="," } }'
}

# Um irmao logico por nucleo fisico dentro da lista recebida. Evita medir
# contencao de SMT quando a intencao e medir contencao de escalonador.
cpus_sem_smt() {
  local lista="${1:-}"
  [[ -z "$lista" ]] && lista="$(cpus_desempenho)"
  local saida
  saida="$(lscpu -e=CPU,CORE 2>/dev/null | tail -n +2)" || { printf '%s' "$lista"; return 0; }
  printf '%s\n' "$saida" | awk -v lista="$lista" '
    BEGIN { n=split(lista, a, ","); for (i=1;i<=n;i++) permitido[a[i]]=1 }
    { if (($1 in permitido) && !(($2) in visto)) { visto[$2]=1; sep=(out==""?"":","); out=out sep $1 } }
    END { print out }'
}

# Numero de CPUs em uma lista no formato "0,2,4" ou "0-3,8".
contar_cpus() {
  printf '%s' "${1:-}" | awk -F, '{ t=0; for (i=1;i<=NF;i++) { if ($i ~ /-/) { split($i,r,"-"); t += r[2]-r[1]+1 } else if ($i != "") t++ } print t }'
}
