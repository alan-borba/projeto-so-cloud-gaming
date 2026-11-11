#!/usr/bin/env bash
# ============================================================================
# amostrar_virtsync.sh - registra, pelo hospedeiro, o atraso do relogio
# VirtualSync da VM, que e o relogio dos timers do convidado no VirtualBox.
#
# Uso (no hospedeiro):
#   scripts/vm/amostrar_virtsync.sh --saida ARQ.csv [--intervalo 15] [--vm NOME]
#
# Roda ate a VM desligar ou ate receber SIGTERM. Para nao competir com a VM,
# lance-o fora das CPUs dela, por exemplo nos nucleos de eficiencia:
#   setsid taskset -c 12-15 nice -n 10 scripts/vm/amostrar_virtsync.sh --saida x.csv &
#
# Por que isto existe. Numa sessao ruim do VirtualBox (19/10, madrugada), o
# VirtualSync ficava ate centenas de milissegundos atras do relogio virtual,
# em "catch-up", e os timers do convidado chegavam com esse atraso. Nada
# disso aparece dentro do convidado; so o depurador do VirtualBox mostra.
# Offset de algumas centenas de microssegundos e normal; dezenas ou
# centenas de milissegundos indicam uma sessao que nao serve para medir.
# ============================================================================
set -euo pipefail

vm="projeto-so-fedora43"; saida=""; intervalo=15
while (( $# )); do
  case "$1" in
    --vm)        vm="$2"; shift 2 ;;
    --saida)     saida="$2"; shift 2 ;;
    --intervalo) intervalo="$2"; shift 2 ;;
    -h|--ajuda)  sed -n '2,19p' "$0"; exit 0 ;;
    *) echo "opcao desconhecida: $1" >&2; exit 2 ;;
  esac
done
[[ -n "$saida" ]] || { echo "informe --saida" >&2; exit 2; }

echo "t_epoch,hora,estado,offset_ns,catchup_pct" > "$saida"
while :; do
  linha="$(VBoxManage debugvm "$vm" info clocks 2>/dev/null | grep -A1 '^VirtSync:' | tr '\n' ' ' || true)"
  if [[ -z "$linha" ]]; then
    # Uma falha pontual do VBoxManage nao encerra a amostragem; so a VM
    # desligada encerra.
    VBoxManage showvminfo "$vm" --machinereadable 2>/dev/null | grep -q '^VMState="running"' || break
    echo "$(date +%s),$(date +%T),falha_leitura,," >> "$saida"
    sleep "$intervalo"; continue
  fi
  estado="$(sed -nE 's/.*\) +([a-z -]+[a-z]) +offset.*/\1/p' <<< "$linha")"
  offset="$(sed -nE 's/.*offset +([0-9]+).*/\1/p' <<< "$linha")"
  taxa="$(sed -nE 's/.*catch-up rate +([0-9]+).*/\1/p' <<< "$linha")"
  echo "$(date +%s),$(date +%T),${estado:-?},${offset:-},${taxa:-}" >> "$saida"
  sleep "$intervalo"
done
