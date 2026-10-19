#!/usr/bin/env bash
# ============================================================================
# validar_vm.sh - valida a VM a partir de um hospedeiro Linux: mecanismos do
# convidado e ameacas que o hospedeiro introduz.
#
# Uso:
#   scripts/vm/validar_vm.sh [--repeticoes 5] [--duracao 20] [--aquecimento 5]
#                            [--resfriamento 5] [--rotulo notebook-alan]
#
# Pre-requisito: VM criada e provisionada (scripts/vm/vm.sh criar e
# provisionar) e ligada com `vm.sh iniciar`, para valer a afinidade.
#
# Etapas:
#   1. registra o hospedeiro (processador, governador, turbo, VirtualBox,
#      afinidade do processo da VM);
#   2. envia o repositorio ao convidado e compila o servidor la dentro;
#   3. roda scripts/vm/validar_convidado.sh no convidado;
#   4. roda o baseline do servidor em tres condicoes do hospedeiro, com a
#      ordem rodando a cada repeticao para nao confundir condicao com deriva
#      termica, e a carga do hospedeiro ligada so depois da calibracao:
#        ocioso      nada alem do sistema no hospedeiro;
#        fora-da-vm  um laco ocupado em cada CPU do hospedeiro que a VM nao
#                    usa (irmaos SMT dos nucleos da VM e nucleos E);
#        todas       um laco ocupado em cada CPU do hospedeiro;
#   5. traz os dados para data/validacao-vm/<id>/.
#
# Saida: data/validacao-vm/<data>__<rotulo>/{hospedeiro.json, hospedeiro.csv,
# validacao/, ameacas/}. A analise e analysis/validacao_vm.py.
# ============================================================================
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../lib/comum.sh"

repeticoes=5; duracao=20; aquecimento=5; resfriamento=5; rotulo="notebook-alan"
# Atraso entre o inicio do servidor e o da carga do hospedeiro; tem de ser
# maior que a calibracao (menos de 1 s) e menor que o aquecimento.
ATRASO_CARGA_S="${ATRASO_CARGA_S:-2}"
while (( $# )); do
  case "$1" in
    --repeticoes)   repeticoes="$2"; shift 2 ;;
    --duracao)      duracao="$2"; shift 2 ;;
    --aquecimento)  aquecimento="$2"; shift 2 ;;
    --resfriamento) resfriamento="$2"; shift 2 ;;
    --rotulo)       rotulo="$2"; shift 2 ;;
    -h|--ajuda)     sed -n '2,28p' "$0"; exit 0 ;;
    *) morrer "opcao desconhecida: $1" ;;
  esac
done

VM="$DIR_SCRIPTS/vm/vm.sh"
VM_NOME="${VM_NOME:-projeto-so-fedora43}"
CPUS_HOSPEDEIRO="${CPUS_HOSPEDEIRO:-$(cpus_sem_smt "$(cpus_desempenho)")}"

ID="$(date +%Y%m%d-%H%M%S)__${rotulo}"
DIR_LOCAL="$DIR_DADOS/validacao-vm/$ID"
DIR_REMOTO="data/validacao-vm/$ID"
mkdir -p "$DIR_LOCAL"
ARQUIVO_LOG="$DIR_LOCAL/execucao.log"; export ARQUIVO_LOG

# CPUs do hospedeiro que a VM nao usa: o complemento de CPUS_HOSPEDEIRO.
cpus_fora_da_vm() {
  local -A da_vm=()
  local c
  local -a lista
  IFS=',' read -ra lista <<< "$CPUS_HOSPEDEIRO"
  for c in "${lista[@]}"; do da_vm[$c]=1; done
  local fora=""
  for (( c = 0; c < $(nproc --all); c++ )); do
    [[ -n "${da_vm[$c]:-}" ]] || fora+="${fora:+,}$c"
  done
  printf '%s' "$fora"
}
CPUS_FORA="$(cpus_fora_da_vm)"
CPUS_TODAS="$(seq -s, 0 $(( $(nproc --all) - 1 )))"

# ---------------------------------------------------------------------------
# Carga no hospedeiro: um laco ocupado por CPU, cada um fixado na sua CPU.
# ---------------------------------------------------------------------------
declare -a PIDS_CARGA=()
iniciar_carga_hospedeiro() {
  local lista="$1" c
  local -a cpus
  IFS=',' read -ra cpus <<< "$lista"
  for c in "${cpus[@]}"; do
    taskset -c "$c" bash -c 'while :; do :; done' &
    PIDS_CARGA+=("$!")
  done
}
parar_carga_hospedeiro() {
  local p
  for p in "${PIDS_CARGA[@]}"; do kill "$p" 2>/dev/null || true; done
  for p in "${PIDS_CARGA[@]}"; do wait "$p" 2>/dev/null || true; done
  PIDS_CARGA=()
}
ao_sair parar_carga_hospedeiro

temperatura_pacote() {
  local z
  for z in /sys/class/thermal/thermal_zone*; do
    [[ "$(cat "$z/type" 2>/dev/null)" == "x86_pkg_temp" ]] && { echo $(( $(cat "$z/temp") / 1000 )); return 0; }
  done
  echo 0
}
# Frequencia media, em MHz, das CPUs do hospedeiro em que a VM roda.
frequencia_vm_mhz() {
  local c soma=0 n=0 f
  local -a cpus
  IFS=',' read -ra cpus <<< "$CPUS_HOSPEDEIRO"
  for c in "${cpus[@]}"; do
    f="$(cat "/sys/devices/system/cpu/cpu$c/cpufreq/scaling_cur_freq" 2>/dev/null || echo 0)"
    soma=$(( soma + f )); n=$(( n + 1 ))
  done
  echo $(( n > 0 ? soma / n / 1000 : 0 ))
}

# ---------------------------------------------------------------------------
secao "Validacao da VM $VM_NOME ($ID)"
VBoxManage showvminfo "$VM_NOME" --machinereadable | grep -q '^VMState="running"' \
  || morrer "a VM esta desligada; rode scripts/vm/vm.sh iniciar"
"$VM" afinidade

pid_vm="$(pgrep -f "VBoxHeadless.*(--startvm|--comment) $VM_NOME( |$)" | head -1 || true)"
afinidade_vm="$( [[ -n "$pid_vm" ]] && taskset -pc "$pid_vm" | sed 's/.*: //' || echo desconhecida)"
jq -n --arg cpu "$(lscpu | sed -n 's/^Model name: *//p')" \
      --arg kernel "$(uname -r)" --arg sistema "$(. /etc/os-release && echo "$PRETTY_NAME")" \
      --arg governor "$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null || echo ?)" \
      --arg no_turbo "$(cat /sys/devices/system/cpu/intel_pstate/no_turbo 2>/dev/null || echo ?)" \
      --arg virtualbox "$(VBoxManage --version)" --arg afinidade_vm "$afinidade_vm" \
      --arg cpus_vm "$CPUS_HOSPEDEIRO" --arg cpus_fora "$CPUS_FORA" \
      --argjson repeticoes "$repeticoes" --argjson duracao "$duracao" --argjson aquecimento "$aquecimento" \
   '{processador:$cpu, sistema:$sistema, kernel:$kernel, governor:$governor, no_turbo:$no_turbo,
     virtualbox:$virtualbox, afinidade_processo_vm:$afinidade_vm,
     cpus_pedidas_para_vm:$cpus_vm, cpus_fora_da_vm:$cpus_fora,
     desenho:{repeticoes:$repeticoes, duracao_s:$duracao, aquecimento_s:$aquecimento,
              condicoes:["ocioso","fora-da-vm","todas"]}}' > "$DIR_LOCAL/hospedeiro.json"
log_info "hospedeiro: governor $(jq -r .governor "$DIR_LOCAL/hospedeiro.json"), no_turbo $(jq -r .no_turbo "$DIR_LOCAL/hospedeiro.json"), VM nas CPUs $afinidade_vm"

secao "Repositorio e compilacao no convidado"
"$VM" enviar-repo
"$VM" ssh "make --no-print-directory -s -C projeto-so/scripts/workload"

secao "Mecanismos do convidado"
"$VM" ssh "cd projeto-so && scripts/vm/validar_convidado.sh --saida $DIR_REMOTO/validacao --rotulo $rotulo" \
  || log_aviso "ha itens criticos falhando no convidado; veja validacao/validacao.md"

secao "Ameacas do hospedeiro: $repeticoes repeticoes x 3 condicoes"
condicoes=(ocioso fora-da-vm todas)
echo "ordem,condicao,repeticao,temp_ini_c,temp_fim_c,freq_ini_mhz,freq_fim_mhz,atraso_carga_s,cpus_ocupadas" > "$DIR_LOCAL/hospedeiro.csv"
ordem=0
for (( rep = 1; rep <= repeticoes; rep++ )); do
  for (( k = 0; k < 3; k++ )); do
    cond="${condicoes[$(( (rep - 1 + k) % 3 ))]}"
    ordem=$(( ordem + 1 ))
    case "$cond" in
      ocioso)     ocupadas="" ;;
      fora-da-vm) ocupadas="$CPUS_FORA" ;;
      todas)      ocupadas="$CPUS_TODAS" ;;
    esac
    # O cgserver calibra o custo do quadro nos primeiros instantes da execucao,
    # medindo tempo de relogio. Se o hospedeiro ja estivesse ocupado, a
    # calibracao contaria o tempo roubado como trabalho e o servidor faria
    # menos trabalho por quadro, o mesmo defeito do piloto de 08/09. Por isso a
    # carga do hospedeiro so comeca ATRASO_CARGA_S depois do servidor, ainda
    # dentro do aquecimento, que e descartado.
    t_ini="$(temperatura_pacote)"; f_ini="$(frequencia_vm_mhz)"
    "$VM" ssh "cd projeto-so && scripts/vm/medir_ameacas.sh --condicao $cond --repeticao $rep \
               --duracao $duracao --aquecimento $aquecimento --saida $DIR_REMOTO/ameacas" &
    pid_medicao=$!
    sleep "$ATRASO_CARGA_S"
    [[ -n "$ocupadas" ]] && iniciar_carga_hospedeiro "$ocupadas"
    wait "$pid_medicao" || log_aviso "[$ordem] a medicao no convidado saiu com erro"
    t_fim="$(temperatura_pacote)"; f_fim="$(frequencia_vm_mhz)"
    parar_carga_hospedeiro
    echo "$ordem,$cond,$rep,$t_ini,$t_fim,$f_ini,$f_fim,$ATRASO_CARGA_S,\"${ocupadas:-nenhuma}\"" >> "$DIR_LOCAL/hospedeiro.csv"
    log_info "[$ordem] $cond rep$rep: ${t_ini}->${t_fim} C, ${f_ini}->${f_fim} MHz"
    sleep "$resfriamento"
  done
done

secao "Dados de volta ao hospedeiro"
"$VM" trazer "$DIR_REMOTO"
log_ok "dados em $DIR_LOCAL"
log_info "analise: .venv/bin/python analysis/validacao_vm.py $DIR_LOCAL"
