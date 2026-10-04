#!/usr/bin/env bash
# ============================================================================
# carga_concorrente.sh - gera o vizinho barulhento que perturba o servidor.
#
# Uso:
#   carga_concorrente.sh iniciar --tipo cpu --workers 4 [--cpus 0,2] \
#                                [--perfil isolamento] --pidfile ARQ
#   carga_concorrente.sh parar --pidfile ARQ
#
# Representa as "aplicacoes concorrentes" do tema 2.1: processos que disputam
# CPU com o servidor de Cloud Gaming no mesmo hospedeiro.
#
# Dois motores, escolhidos automaticamente:
#   stress-ng  - preferido, com tipos de carga variados e intensidade estavel;
#   laco puro  - reserva sem dependencia externa, apenas CPU.
# O motor efetivamente usado e registrado no pidfile e vai para os metadados
# da execucao, porque muda a natureza da carga e precisa constar no artigo.
#
# A carga nunca e lancada com nohup solto: cada worker fica em um grupo de
# processos proprio para que `parar` derrube tudo, inclusive se o driver
# morrer no meio da rodada.
# ============================================================================
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../lib/comum.sh"
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../lib/isolamento.sh"

acao="${1:-}"; shift || true

tipo="cpu"; workers=4; cpus=""; perfil="nenhuma"; pidfile=""; motor="auto"
tamanho_mem="256M"; duracao=0

while (( $# )); do
  case "$1" in
    --tipo)     tipo="$2"; shift 2 ;;
    --workers)  workers="$2"; shift 2 ;;
    --cpus)     cpus="$2"; shift 2 ;;
    --perfil)   perfil="$2"; shift 2 ;;
    --pidfile)  pidfile="$2"; shift 2 ;;
    --motor)    motor="$2"; shift 2 ;;
    --memoria)  tamanho_mem="$2"; shift 2 ;;
    --duracao)  duracao="$2"; shift 2 ;;
    *) morrer "opcao desconhecida: $1" ;;
  esac
done

[[ -n "$pidfile" ]] || morrer "--pidfile e obrigatorio"

# ---------------------------------------------------------------------------
parar_carga() {
  [[ -f "$pidfile" ]] || { log_debug "sem pidfile, nada a parar"; return 0; }
  local pid
  while read -r pid; do
    [[ "$pid" =~ ^[0-9]+$ ]] || continue
    matar_arvore "$pid"
  done < <(grep -E '^[0-9]+$' "$pidfile" || true)
  rm -f "$pidfile"
  log_info "carga concorrente encerrada"
}

# ---------------------------------------------------------------------------
escolher_motor() {
  if [[ "$motor" == "auto" ]]; then
    tem_comando stress-ng && motor="stress-ng" || motor="laco"
  fi
  if [[ "$motor" == "stress-ng" ]] && ! tem_comando stress-ng; then
    log_aviso "stress-ng ausente; caindo para o motor de laco puro (so carga de CPU)"
    motor="laco"
  fi
  if [[ "$motor" == "laco" && "$tipo" != "cpu" ]]; then
    morrer "o motor de laco so gera carga de CPU; instale stress-ng para tipo=$tipo"
  fi
}

# Monta o comando de um worker conforme o tipo de carga.
comando_worker() {
  if [[ "$motor" == "stress-ng" ]]; then
    case "$tipo" in
      cpu)    printf '%s\0' stress-ng --cpu 1 --cpu-method matrixprod --timeout 0 --quiet ;;
      memoria) printf '%s\0' stress-ng --vm 1 --vm-bytes "$tamanho_mem" --vm-keep --timeout 0 --quiet ;;
      io)     printf '%s\0' stress-ng --hdd 1 --hdd-bytes 64M --timeout 0 --quiet ;;
      mista)  printf '%s\0' stress-ng --cpu 1 --vm 1 --vm-bytes 64M --timeout 0 --quiet ;;
      *) morrer "tipo de carga desconhecido: $tipo" ;;
    esac
  else
    # Laco de CPU sem dependencia externa. Aritmetica em bash e lenta, mas o
    # objetivo e ocupar a CPU, nao ser eficiente.
    printf '%s\0' bash -c 'x=0; while :; do x=$(( (x + 1) % 1000000 )); done'
  fi
}

iniciar_carga() {
  escolher_motor
  [[ -f "$pidfile" ]] && morrer "$pidfile ja existe; rode 'parar' antes"
  mkdir -p "$(dirname "$pidfile")"
  : > "$pidfile"

  # Prefixo de mitigacao aplicado a carga: cpu.max, cpu.weight, nice ou
  # taskset, conforme o perfil da configuracao em teste.
  CPUS_CARGA="${CPUS_CARGA:-$cpus}"
  montar_lancador carga "$perfil"
  local -a prefixo=("${LANCADOR[@]}")

  # Fixacao explicita por --cpus tem precedencia quando o perfil nao fixa nada.
  if [[ -n "$cpus" && "$perfil" != "isolamento" ]]; then
    prefixo=(taskset -c "$cpus" "${prefixo[@]}")
  fi

  local -a cmd=()
  mapfile -d '' -t cmd < <(comando_worker)

  log_info "subindo $workers worker(s) de carga tipo=$tipo motor=$motor perfil=$perfil${cpus:+ cpus=$cpus}"

  # Cada worker vai para uma sessao propria com `setsid --fork`, de modo que o
  # pid registrado seja lider do grupo de processos. Isso importa porque
  # stress-ng cria filhos: matar so o processo pai deixaria a carga viva e
  # contaminaria a repeticao seguinte. Como setsid --fork faz o pai sair, o
  # pid nao pode vir de $!; o proprio worker anota o seu antes do exec.
  local i
  for (( i = 0; i < workers; i++ )); do
    setsid --fork bash -c 'echo $$ >> "$1"; shift; exec "$@"' _ \
      "$pidfile" "${prefixo[@]}" "${cmd[@]}" >/dev/null 2>&1 || true
  done

  # Espera os pids aparecerem no arquivo antes de seguir.
  esperar_por 5 "[[ \$(grep -cE '^[0-9]+\$' '$pidfile' || echo 0) -ge $workers ]]" \
    || log_aviso "nem todos os workers registraram pid a tempo"

  # Metadados da carga viajam junto com o pidfile para entrar nos dados brutos.
  {
    echo "# tipo=$tipo"
    echo "# workers=$workers"
    echo "# motor=$motor"
    echo "# perfil=$perfil"
    echo "# cpus=${cpus:-todas}"
    echo "# comando=${cmd[*]}"
    echo "# prefixo=${prefixo[*]:-nenhum}"
  } >> "$pidfile"

  # Confirma que os workers sobreviveram ao primeiro instante. Um worker que
  # morre na largada produziria uma "perturbacao" que nunca existiu.
  sleep 0.3
  local vivos=0
  while read -r pid; do
    [[ "$pid" =~ ^[0-9]+$ ]] && kill -0 "$pid" 2>/dev/null && vivos=$(( vivos + 1 )) || true
  done < <(grep -E '^[0-9]+$' "$pidfile")
  (( vivos == workers )) || morrer "apenas $vivos de $workers workers subiram; verifique o motor $motor"
  log_ok "carga concorrente ativa com $vivos worker(s)"

  if (( duracao > 0 )); then
    ( sleep "$duracao"; "$0" parar --pidfile "$pidfile" ) >/dev/null 2>&1 &
  fi
}

case "$acao" in
  iniciar) iniciar_carga ;;
  parar)   parar_carga ;;
  *) morrer "uso: $0 {iniciar|parar} --pidfile ARQ [opcoes]" ;;
esac
