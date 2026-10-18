#!/usr/bin/env bash
# ============================================================================
# medir_ameacas.sh - mede, dentro da VM, o baseline do servidor sob uma
# condicao do hospedeiro, para dimensionar o ruido que a virtualizacao traz.
#
# Uso (no convidado, a partir da raiz do repositorio):
#   scripts/vm/medir_ameacas.sh --condicao NOME --saida DIR
#                               [--repeticao N | --repeticoes K]
#                               [--duracao 20] [--aquecimento 5] [--pausa 5]
#
#   --condicao   rotulo do estado do hospedeiro: ocioso, ocupado, ...
#   --repeticao  numero desta execucao (uma so), quando outro script
#                orquestra as condicoes, como scripts/vm/validar_vm.sh
#   --repeticoes executa K repeticoes seguidas desta condicao (uso manual,
#                por exemplo num hospedeiro Windows)
#
# Por que isto existe. Numa VM ha dois escalonadores: o do convidado, que o
# experimento mede, e o do hospedeiro, que decide quando cada vCPU roda. Se o
# hospedeiro tira a CPU de uma vCPU, o servidor atrasa sem que a fila do
# convidado explique o atraso. Este script roda o servidor sozinho (sem carga
# no convidado) e registra, junto dos quadros, o tempo roubado e a pressao de
# CPU do convidado. Comparar condicoes do hospedeiro mostra o tamanho dessa
# ameaca e se o convidado consegue enxerga-la.
#
# Sem carga concorrente o cgserver calibra o custo do quadro corretamente,
# entao este teste vale com qualquer versao do servidor.
# ============================================================================
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../lib/comum.sh"

condicao=""; saida=""; repeticao=""; repeticoes=""
duracao=20; aquecimento=5; pausa=5
# Particao e workload iguais aos do desenho experimental (config/experimento.yaml).
PARTICAO="${PARTICAO:-0-3}"
CPUS_INSTRUMENTACAO="${CPUS_INSTRUMENTACAO:-4,5}"
FPS=60; TRABALHO_MS=10.0; FRACAO_RENDER=0.6; BUFFER_KIB=4096

while (( $# )); do
  case "$1" in
    --condicao)    condicao="$2"; shift 2 ;;
    --saida)       saida="$2"; shift 2 ;;
    --repeticao)   repeticao="$2"; shift 2 ;;
    --repeticoes)  repeticoes="$2"; shift 2 ;;
    --duracao)     duracao="$2"; shift 2 ;;
    --aquecimento) aquecimento="$2"; shift 2 ;;
    --pausa)       pausa="$2"; shift 2 ;;
    -h|--ajuda)    sed -n '2,27p' "$0"; exit 0 ;;
    *) morrer "opcao desconhecida: $1" ;;
  esac
done
[[ -n "$condicao" && -n "$saida" ]] || morrer "informe --condicao e --saida"
[[ -n "$repeticao" || -n "$repeticoes" ]] || repeticao=1

CGSERVER="$DIR_BIN/cgserver"
[[ -x "$CGSERVER" ]] || make --no-print-directory -s -C "$DIR_SCRIPTS/workload" >/dev/null
[[ -x "$CGSERVER" ]] || morrer "cgserver nao compilou; rode make -C scripts/workload"

# O proprio medidor fica fora da particao, como o driver do experimento.
taskset -pc "$CPUS_INSTRUMENTACAO" $$ >/dev/null

# Iteracoes fixas. Usado a mao, este script pode rodar com o hospedeiro ja
# ocupado, e um servidor que calibra no inicio de cada execucao contaria o
# tempo roubado como trabalho (o defeito 6.1 do diagnostico de 04/10). Por
# isso a primeira execucao "ocioso" grava as iteracoes calibradas em
# $saida/iteracoes.env, e as execucoes seguintes as reaproveitam quando o
# cgserver aceita iteracoes fixas (opcoes --iteracoes-render e
# --iteracoes-encode, previstas na Fase 1). Sem esse suporte, so avisa.
ARQ_ITERACOES="$saida/iteracoes.env"
declare -a OPCOES_ITERACOES=()
if [[ -f "$ARQ_ITERACOES" ]]; then
  if "$CGSERVER" --ajuda 2>&1 | grep -q -- '--iteracoes-render'; then
    # shellcheck disable=SC1090
    source "$ARQ_ITERACOES"
    OPCOES_ITERACOES=(--iteracoes-render "$ITERACOES_RENDER" --iteracoes-encode "$ITERACOES_ENCODE")
    log_info "usando as iteracoes calibradas com o hospedeiro ocioso: $ITERACOES_RENDER e $ITERACOES_ENCODE"
  else
    log_aviso "este cgserver calibra a cada execucao; com o hospedeiro ocupado, a calibracao fica contaminada"
  fi
elif [[ "$condicao" != "ocioso" ]]; then
  log_aviso "rode primeiro a condicao 'ocioso': ela grava as iteracoes que as demais reaproveitam"
fi

# Linha agregada de /proc/stat: user nice system idle iowait irq softirq steal.
ler_stat() { awk '/^cpu /{print $2, $3, $4, $5, $6, $7, $8, $9}' /proc/stat; }
ler_psi()  { sed -n 's/^some .*total=\([0-9]*\).*/\1/p' /proc/pressure/cpu; }

uma_execucao() {
  local rep="$1"
  local dir="$saida/$condicao/rep$rep"
  mkdir -p "$dir"
  local stat0 stat1 psi0 psi1 t0 t1
  stat0="$(ler_stat)"; psi0="$(ler_psi)"; t0="$(date -Iseconds)"

  taskset -c "$PARTICAO" "$CGSERVER" \
    --fps "$FPS" --trabalho-ms "$TRABALHO_MS" --fracao-render "$FRACAO_RENDER" \
    --buffer-kib "$BUFFER_KIB" --duracao "$duracao" --aquecimento "$aquecimento" \
    --saida "$dir/quadros.csv" --rotulo "ameaca-$condicao" --quiet "${OPCOES_ITERACOES[@]}"

  stat1="$(ler_stat)"; psi1="$(ler_psi)"; t1="$(date -Iseconds)"

  if [[ "$condicao" == "ocioso" && ! -f "$ARQ_ITERACOES" ]]; then
    sed -n 's/^# iteracoes_render=/ITERACOES_RENDER=/p; s/^# iteracoes_encode=/ITERACOES_ENCODE=/p' \
      "$dir/quadros.csv" > "$ARQ_ITERACOES"
  fi

  # Diferencas de /proc/stat em ticks de USER_HZ (100 por segundo).
  local -a a b
  read -ra a <<< "$stat0"; read -ra b <<< "$stat1"
  local total=0 i
  for i in 0 1 2 3 4 5 6 7; do total=$(( total + b[i] - a[i] )); done
  jq -n --arg condicao "$condicao" --argjson repeticao "$rep" \
        --arg inicio "$t0" --arg fim "$t1" \
        --arg particao "$PARTICAO" --arg instrumentacao "$CPUS_INSTRUMENTACAO" \
        --argjson duracao "$duracao" --argjson aquecimento "$aquecimento" \
        --argjson ticks_total "$total" --argjson ticks_steal "$(( b[7] - a[7] ))" \
        --argjson ticks_idle "$(( b[3] - a[3] ))" --argjson psi_cpu_some_us "$(( psi1 - psi0 ))" \
        --arg kernel "$(uname -r)" \
     '{condicao:$condicao, repeticao:$repeticao, inicio:$inicio, fim:$fim,
       particao:$particao, instrumentacao:$instrumentacao,
       duracao_s:$duracao, aquecimento_s:$aquecimento, kernel:$kernel,
       convidado:{ticks_total:$ticks_total, ticks_steal:$ticks_steal, ticks_idle:$ticks_idle,
                  steal_pct:(if $ticks_total > 0 then 100 * $ticks_steal / $ticks_total else 0 end),
                  psi_cpu_some_us:$psi_cpu_some_us}}' > "$dir/execucao.json"
  log_ok "[$condicao rep$rep] $(grep -vc '^#' "$dir/quadros.csv") linhas; tempo roubado $(jq -r '.convidado.steal_pct|.*100|round/100' "$dir/execucao.json")%"
}

if [[ -n "$repeticoes" ]]; then
  for (( r = 1; r <= repeticoes; r++ )); do
    (( r > 1 )) && sleep "$pausa"
    uma_execucao "$r"
  done
else
  uma_execucao "$repeticao"
fi
