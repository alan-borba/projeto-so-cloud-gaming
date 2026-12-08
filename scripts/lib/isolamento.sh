#!/usr/bin/env bash
# ============================================================================
# isolamento.sh - mecanismos de isolamento e priorizacao de CPU.
#
# Traduz o nome de um perfil de mitigacao no prefixo de comando que aplica o
# mecanismo correspondente do Sistema Operacional.
#
# Mecanismos cobertos, todos citados no roteiro do tema 2.1:
#   afinidade    -> sched_setaffinity via taskset
#   isolamento   -> conjuntos de CPU disjuntos para servidor e carga
#   cpu_max      -> cgroup v2 cpu.max (cota absoluta de banda de CPU)
#   cpu_max_10ms -> a mesma cota, com periodo de 10 ms
#   cpu_weight   -> cgroup v2 cpu.weight (peso relativo no CFS/EEVDF)
#   prioridade   -> nice, e chrt SCHED_FIFO quando ha permissao
#
# ARMADILHA IMPORTANTE, verificada nesta maquina: o controlador cpuset NAO e
# delegado ao slice do usuario. systemd-run --user -p AllowedCPUs=... ACEITA a
# opcao e NAO a aplica, em silencio. Por isso a fixacao de CPU aqui usa
# taskset, e detectar_capacidades() marca o que realmente funciona.
# ============================================================================

[[ -n "${_ISOLAMENTO_CARREGADO:-}" ]] && return 0
_ISOLAMENTO_CARREGADO=1

source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/comum.sh"

# ---------------------------------------------------------------------------
# Deteccao de capacidades reais do ambiente.
# Preenche variaveis CAP_* com sim/nao e explica o motivo quando for nao.
# ---------------------------------------------------------------------------
CAP_CPU_QUOTA="nao"; CAP_CPU_WEIGHT="nao"; CAP_CPUSET_CGROUP="nao"
CAP_RT="nao"; CAP_NICE_NEG="nao"; CAP_TASKSET="nao"
MOTIVO_CPUSET=""; MOTIVO_RT=""

detectar_capacidades() {
  local cg_usuario="/sys/fs/cgroup/user.slice/user-$(id -u).slice/user@$(id -u).service"
  local controladores=""
  [[ -r "$cg_usuario/cgroup.controllers" ]] && controladores="$(cat "$cg_usuario/cgroup.controllers")"

  [[ " $controladores " == *" cpu "* ]] && { CAP_CPU_QUOTA="sim"; CAP_CPU_WEIGHT="sim"; }

  if [[ " $controladores " == *" cpuset "* ]]; then
    CAP_CPUSET_CGROUP="sim"
  else
    MOTIVO_CPUSET="controlador cpuset nao delegado ao user@$(id -u).service; usando taskset"
  fi

  tem_comando taskset && CAP_TASKSET="sim"

  if chrt -f 1 true >/dev/null 2>&1; then
    CAP_RT="sim"
  else
    MOTIVO_RT="RLIMIT_RTPRIO=$(ulimit -r 2>/dev/null || echo 0); rode scripts/setup/habilitar_recursos_privilegiados.sh"
  fi

  # `nice` sai com codigo 0 mesmo quando nao consegue baixar a prioridade,
  # entao o teste le o nice efetivo em vez de confiar no codigo de saida.
  [[ "$(nice -n -1 nice 2>/dev/null)" == "-1" ]] && CAP_NICE_NEG="sim"

  export CAP_CPU_QUOTA CAP_CPU_WEIGHT CAP_CPUSET_CGROUP CAP_RT CAP_NICE_NEG CAP_TASKSET
}

relatar_capacidades() {
  detectar_capacidades
  printf '%-22s %s\n' \
    "cgroup cpu.max"    "$CAP_CPU_QUOTA" \
    "cgroup cpu.weight" "$CAP_CPU_WEIGHT" \
    "cgroup cpuset"     "$CAP_CPUSET_CGROUP${MOTIVO_CPUSET:+  ($MOTIVO_CPUSET)}" \
    "taskset (afinidade)" "$CAP_TASKSET" \
    "SCHED_FIFO (chrt)" "$CAP_RT${MOTIVO_RT:+  ($MOTIVO_RT)}" \
    "nice negativo"     "$CAP_NICE_NEG"
}

# ---------------------------------------------------------------------------
# montar_lancador PAPEL PERFIL
#
# PAPEL  : servidor | carga
# PERFIL : nenhuma | afinidade | isolamento | cpu_max | cpu_max_10ms | cpu_weight
#          | prioridade
#
# Le do ambiente:
#   CPUS_PARTICAO    conjunto de CPUs dedicado ao experimento inteiro
#   CPUS_SERVIDOR    subconjunto reservado ao servidor nos perfis que o fixam
#   CPUS_CARGA       subconjunto da carga no perfil isolamento
#   COTA_CARGA_PCT, PESO_SERVIDOR, PESO_CARGA, NICE_CARGA, NICE_SERVIDOR,
#   PRIO_RT_SERVIDOR conforme o perfil em config/perfis/
#
# Preenche o array global LANCADOR com o prefixo de comando.
#
# Sobre a particao: TODAS as configuracoes, inclusive a sem mitigacao, ficam
# confinadas a CPUS_PARTICAO. A particao nao e uma mitigacao, e uma variavel de
# CONTROLE: ela define a fatia de maquina sob estudo e a mantem identica entre
# as configuracoes. Sem ela, "8 processos concorrentes" em uma maquina de 16
# CPUs seria uma loteria, porque o escalonador espalharia a carga e o servidor
# poderia nem sentir a disputa. Com ela, o nivel de contencao vira um fator
# controlado. A particao tambem exclui os E-cores, cuja capacidade menor
# contaminaria a comparacao.
# ---------------------------------------------------------------------------
declare -a LANCADOR=()

montar_lancador() {
  local papel="$1" perfil="$2"
  local -a cgroup_parte=() cpu_parte=()
  LANCADOR=()
  # systemd 254+ expande variaveis nos argumentos do comando, inclusive com
  # --scope: "$$" vira "$" e "${pids[@]}" vira vazio, o que quebra o script do
  # coordenador da carga. Versoes antigas nao conhecem a opcao.
  local -a sem_expansao=()
  [[ "$(systemd-run --help 2>/dev/null)" == *--expand-environment* ]] && sem_expansao=(--expand-environment=no)
  [[ "${_CAPACIDADES_DETECTADAS:-}" == "1" ]] || { detectar_capacidades; _CAPACIDADES_DETECTADAS=1; }

  # Confinamento padrao a particao experimental, valido para os dois papeis.
  [[ -n "${CPUS_PARTICAO:-}" ]] && cpu_parte=(taskset -c "$CPUS_PARTICAO")

  case "$perfil" in
    nenhuma)
      # Perturbacao pura: servidor e carga compartilham a particao inteira,
      # sem nenhum mecanismo de isolamento entre eles. E o ponto de comparacao
      # de todos os demais perfis.
      ;;

    afinidade)
      # Fixa o servidor em um subconjunto homogeneo. A carga continua livre na
      # particao e ainda pode cair sobre as mesmas CPUs, o que separa o efeito
      # de "parar de migrar" do efeito de "parar de competir".
      if [[ "$papel" == "servidor" ]]; then
        _exigir_var CPUS_SERVIDOR "$perfil"
        cpu_parte=(taskset -c "$CPUS_SERVIDOR")
      fi
      ;;

    isolamento)
      # Particiona a particao: servidor e carga em conjuntos disjuntos. E o
      # mecanismo mais forte, porque elimina a disputa na runqueue em vez de
      # apenas reponderar o compartilhamento.
      if [[ "$papel" == "servidor" ]]; then
        _exigir_var CPUS_SERVIDOR "$perfil"
        cpu_parte=(taskset -c "$CPUS_SERVIDOR")
      else
        _exigir_var CPUS_CARGA "$perfil"
        cpu_parte=(taskset -c "$CPUS_CARGA")
      fi
      ;;

    cpu_max|cpu_max_10ms)
      # Cota absoluta de banda de CPU para a carga. O escalonador estrangula a
      # carga ao fim de cada periodo, o que aparece em cpu.stat como
      # nr_throttled e throttled_usec. O servidor segue sem restricao.
      # PERIODO_COTA_MS, quando o perfil define, troca o periodo padrao de
      # 100 ms (perfil cpu_max_10ms, teste complementar do 5o Entregavel).
      if [[ "$papel" == "carga" ]]; then
        [[ "$CAP_CPU_QUOTA" == "sim" ]] || morrer "perfil $perfil exige o controlador cpu delegado"
        _exigir_var COTA_CARGA_PCT "$perfil"
        cgroup_parte=(systemd-run --user --scope --quiet --collect "${sem_expansao[@]}"
                      -p "CPUQuota=${COTA_CARGA_PCT}%")
        if [[ -n "${PERIODO_COTA_MS:-}" ]]; then
          cgroup_parte+=(-p "CPUQuotaPeriodSec=${PERIODO_COTA_MS}ms")
        fi
        cgroup_parte+=(--)
      fi
      ;;

    cpu_weight)
      # Reponderacao relativa. Sob disputa o escalonador divide a CPU na
      # proporcao dos pesos, mas nao impede a preempcao: a expectativa e que a
      # media melhore mais do que a cauda.
      [[ "$CAP_CPU_WEIGHT" == "sim" ]] || morrer "perfil cpu_weight exige o controlador cpu delegado"
      if [[ "$papel" == "servidor" ]]; then
        _exigir_var PESO_SERVIDOR "$perfil"
        cgroup_parte=(systemd-run --user --scope --quiet --collect "${sem_expansao[@]}"
                      -p "CPUWeight=${PESO_SERVIDOR}" --)
      else
        _exigir_var PESO_CARGA "$perfil"
        cgroup_parte=(systemd-run --user --scope --quiet --collect "${sem_expansao[@]}"
                      -p "CPUWeight=${PESO_CARGA}" --)
      fi
      ;;

    prioridade)
      # Sem privilegio so da para rebaixar a carga com nice positivo. Com
      # RLIMIT_RTPRIO liberado, o servidor sobe para SCHED_FIFO, que e o caso
      # realmente interessante para latencia de quadro.
      if [[ "$papel" == "servidor" ]]; then
        if [[ "$CAP_RT" == "sim" && -n "${PRIO_RT_SERVIDOR:-}" ]]; then
          cgroup_parte=(chrt -f "$PRIO_RT_SERVIDOR")
        elif [[ "$CAP_NICE_NEG" == "sim" && -n "${NICE_SERVIDOR:-}" ]]; then
          cgroup_parte=(nice -n "$NICE_SERVIDOR")
        else
          log_aviso "perfil prioridade sem privilegio: o servidor fica em nice 0 e so a carga e rebaixada"
        fi
      else
        _exigir_var NICE_CARGA "$perfil"
        cgroup_parte=(nice -n "$NICE_CARGA")
      fi
      ;;

    *)
      morrer "perfil de mitigacao desconhecido: $perfil"
      ;;
  esac

  # Ordem: primeiro o que cria o cgroup ou muda a politica, depois a afinidade.
  # systemd-run --scope faz exec no comando seguinte, entao o pid observado
  # continua sendo o do processo final, e a afinidade posta por taskset e
  # herdada normalmente.
  LANCADOR=("${cgroup_parte[@]}" "${cpu_parte[@]}")
  log_debug "lancador[$papel/$perfil] = ${LANCADOR[*]:-<vazio>}"
}

_exigir_var() {
  local nome="$1" perfil="$2"
  [[ -n "${!nome:-}" ]] || morrer "perfil '$perfil' exige a variavel $nome (defina em config/perfis/$perfil.yaml)"
}

# ---------------------------------------------------------------------------
# Descobre o caminho do cgroup de um pid, para ler cpu.stat e cpu.pressure.
# ---------------------------------------------------------------------------
cgroup_de_pid() {
  local pid="$1" rel
  rel="$(awk -F: '$1=="0"{print $3}' "/proc/$pid/cgroup" 2>/dev/null)" || return 1
  [[ -z "$rel" ]] && return 1
  printf '/sys/fs/cgroup%s' "$rel"
}

# ---------------------------------------------------------------------------
# Espera o processo migrar para o escopo transitorio criado por systemd-run.
#
# systemd-run --scope cria a unidade e so entao move o processo para o cgroup
# novo. Consultar o cgroup logo apos o `&` pega o processo ainda no cgroup do
# driver, e a conferencia leria os valores errados: foi exatamente o que
# aconteceu antes desta funcao existir, com cpu.weight aparecendo como 100.
#
# Chame apenas para perfis que criam escopo proprio; nos demais o processo
# permanece no cgroup do driver de proposito e a espera so gastaria tempo.
# ---------------------------------------------------------------------------
aguardar_escopo_proprio() {
  local pid="$1" limite_ms="${2:-3000}"
  local meu dele n=0
  meu="$(awk -F: '$1=="0"{print $3}' /proc/self/cgroup 2>/dev/null || echo "")"
  while (( n * 50 < limite_ms )); do
    kill -0 "$pid" 2>/dev/null || return 1
    dele="$(awk -F: '$1=="0"{print $3}' "/proc/$pid/cgroup" 2>/dev/null || echo "")"
    [[ -n "$dele" && "$dele" != "$meu" ]] && return 0
    sleep 0.05
    n=$(( n + 1 ))
  done
  log_aviso "pid $pid nao migrou para escopo proprio em ${limite_ms}ms"
  return 1
}

# ---------------------------------------------------------------------------
# Verifica, depois que o processo ja subiu, se a mitigacao realmente pegou.
# Retorna erro diante de qualquer divergencia: uma configuracao inerte nao
# pode ser aceita como dado experimental. O resumo legivel fica na global
# CONFERENCIA_VALOR para ser gravado em execucao.json.
# ---------------------------------------------------------------------------
CONFERENCIA_VALOR=""

_afinidade_canonica() {
  local lista="$1"
  taskset -c "$lista" bash -c "awk '/^Cpus_allowed_list:/{print \$2}' /proc/self/status" 2>/dev/null
}

conferir_mitigacao() {
  local pid="$1" perfil="$2" papel="$3"
  local cg afinidade esperada valor politica prioridade nice quota periodo pct
  CONFERENCIA_VALOR=""
  kill -0 "$pid" 2>/dev/null || { log_erro "conferencia: pid $pid ($papel) nao esta vivo"; return 1; }
  [[ "${_CAPACIDADES_DETECTADAS:-}" == "1" ]] || { detectar_capacidades; _CAPACIDADES_DETECTADAS=1; }

  # Todo processo medido deve permanecer na particao. Afinidade e isolamento
  # apenas estreitam esse conjunto para o papel correspondente.
  esperada="$CPUS_PARTICAO"
  if [[ "$papel" == "servidor" && ( "$perfil" == "afinidade" || "$perfil" == "isolamento" ) ]]; then
    esperada="$CPUS_SERVIDOR"
  elif [[ "$papel" == "carga" && "$perfil" == "isolamento" ]]; then
    esperada="$CPUS_CARGA"
  fi
  esperada="$(_afinidade_canonica "$esperada")"
  afinidade="$(awk '/^Cpus_allowed_list:/{print $2}' "/proc/$pid/status" 2>/dev/null || true)"
  if [[ -z "$esperada" || "$afinidade" != "$esperada" ]]; then
    log_erro "conferencia: pid $pid ($papel) afinidade=$afinidade, esperado=$esperada"
    return 1
  fi
  CONFERENCIA_VALOR="afinidade=$afinidade"

  case "$perfil" in
    nenhuma|afinidade|isolamento)
      ;;
    cpu_max|cpu_max_10ms)
      if [[ "$papel" == "carga" ]]; then
        cg="$(cgroup_de_pid "$pid")" || { log_erro "conferencia: cgroup da carga indisponivel"; return 1; }
        read -r quota periodo < "$cg/cpu.max" || return 1
        [[ "$quota" =~ ^[0-9]+$ && "$periodo" =~ ^[0-9]+$ ]] || {
          log_erro "conferencia: cpu.max invalido: $quota $periodo"; return 1; }
        pct=$(( quota * 100 / periodo ))
        [[ "$pct" -eq "$COTA_CARGA_PCT" ]] || {
          log_erro "conferencia: cpu.max=${pct}%, esperado=${COTA_CARGA_PCT}%"; return 1; }
        # O periodo tambem e conferido: sem PERIODO_COTA_MS, o padrao de 100 ms.
        [[ "$periodo" -eq $(( ${PERIODO_COTA_MS:-100} * 1000 )) ]] || {
          log_erro "conferencia: periodo do cpu.max=${periodo} us, esperado=$(( ${PERIODO_COTA_MS:-100} * 1000 )) us"; return 1; }
        CONFERENCIA_VALOR+=";cpu.max=$quota $periodo"
      fi
      ;;
    cpu_weight)
      cg="$(cgroup_de_pid "$pid")" || { log_erro "conferencia: cgroup de $papel indisponivel"; return 1; }
      valor="$(cat "$cg/cpu.weight" 2>/dev/null || true)"
      [[ "$papel" == "servidor" ]] && esperada="$PESO_SERVIDOR" || esperada="$PESO_CARGA"
      [[ "$valor" == "$esperada" ]] || {
        log_erro "conferencia: cpu.weight=$valor para $papel, esperado=$esperada"; return 1; }
      CONFERENCIA_VALOR+=";cpu.weight=$valor"
      ;;
    prioridade)
      nice="$(ps -o ni= -p "$pid" 2>/dev/null | tr -d ' ' || true)"
      if [[ "$papel" == "carga" ]]; then
        [[ "$nice" == "$NICE_CARGA" ]] || {
          log_erro "conferencia: nice da carga=$nice, esperado=$NICE_CARGA"; return 1; }
        CONFERENCIA_VALOR+=";nice=$nice"
      elif [[ "$CAP_RT" == "sim" && -n "${PRIO_RT_SERVIDOR:-}" ]]; then
        politica="$(chrt -p "$pid" 2>/dev/null | awk -F: '/policy/{gsub(/^ +/,"",$2); print $2}')"
        prioridade="$(chrt -p "$pid" 2>/dev/null | awk -F: '/priority/{gsub(/^ +/,"",$2); print $2}')"
        [[ "$politica" == "SCHED_FIFO" && "$prioridade" == "$PRIO_RT_SERVIDOR" ]] || {
          log_erro "conferencia: politica=$politica prioridade=$prioridade, esperado=SCHED_FIFO/$PRIO_RT_SERVIDOR"; return 1; }
        CONFERENCIA_VALOR+=";politica=$politica;prioridade=$prioridade"
      elif [[ "$CAP_NICE_NEG" == "sim" && -n "${NICE_SERVIDOR:-}" ]]; then
        [[ "$nice" == "$NICE_SERVIDOR" ]] || {
          log_erro "conferencia: nice do servidor=$nice, esperado=$NICE_SERVIDOR"; return 1; }
        CONFERENCIA_VALOR+=";nice=$nice"
      else
        [[ "$nice" == "0" ]] || { log_erro "conferencia: nice do servidor=$nice, esperado=0"; return 1; }
        CONFERENCIA_VALOR+=";nice=0;carga_rebaixada=true"
      fi
      ;;
    *) log_erro "conferencia: perfil desconhecido $perfil"; return 1 ;;
  esac
  log_info "conferencia: pid $pid ($papel) $CONFERENCIA_VALOR"
  return 0
}
