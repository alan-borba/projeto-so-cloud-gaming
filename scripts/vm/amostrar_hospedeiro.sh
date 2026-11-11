#!/usr/bin/env bash
# ============================================================================
# amostrar_hospedeiro.sh - registra, pelo hospedeiro, o que o convidado nao
# consegue ver durante uma rodada.
#
# Uso (no hospedeiro):
#   scripts/vm/amostrar_hospedeiro.sh --saida-dir DIR [--intervalo 5]
#                                     [--vm NOME] [--cpus-vm 0,2,4,6,8,10]
#
# Grava em DIR:
#   hospedeiro.csv  a cada --intervalo s: temperatura do pacote, frequencia
#                   media das CPUs da VM e ocupacao de cada CPU do hospedeiro,
#                   com os agregados das CPUs da VM, dos irmaos SMT delas e
#                   dos nucleos de eficiencia;
#   virtsync.csv    a cada 15 s: estado e atraso do relogio VirtualSync, que
#                   entrega os timers do convidado;
#   processos.txt   a cada 60 s: os 5 processos do hospedeiro que mais usaram
#                   CPU no ultimo intervalo (fica so na maquina local, fora do
#                   git, porque lista os programas abertos no hospedeiro).
#
# Por que isto existe. A validacao de 18/10 e o piloto de 19/10 mostraram que
# o VirtualBox nao informa tempo roubado ao convidado e que um atraso do
# VirtualSync atrasa os timers do convidado sem deixar rastro dentro dele.
# Temperatura e frequencia tambem so existem no hospedeiro. Sem este registro,
# uma interferencia do hospedeiro seria atribuida a configuracao em teste.
#
# Para nao competir com a VM, lance-o fora das CPUs dela, por exemplo:
#   setsid taskset -c 12-15 nice -n 10 scripts/vm/amostrar_hospedeiro.sh ...
# Roda ate receber SIGTERM. Uma falha pontual de leitura nao encerra a
# amostragem: a linha sai com o campo vazio.
# ============================================================================
set -uo pipefail

vm="projeto-so-fedora43"; dir=""; intervalo=5; cpus_vm="0,2,4,6,8,10"
while (( $# )); do
  case "$1" in
    --vm)        vm="$2"; shift 2 ;;
    --saida-dir) dir="$2"; shift 2 ;;
    --intervalo) intervalo="$2"; shift 2 ;;
    --cpus-vm)   cpus_vm="$2"; shift 2 ;;
    -h|--ajuda)  sed -n '2,31p' "$0"; exit 0 ;;
    *) echo "opcao desconhecida: $1" >&2; exit 2 ;;
  esac
done
[[ -n "$dir" ]] || { echo "informe --saida-dir" >&2; exit 2; }
mkdir -p "$dir"

# Irmaos SMT das CPUs da VM, lidos da topologia do hospedeiro.
irmaos=""
IFS=',' read -ra lista_vm <<< "$cpus_vm"
for c in "${lista_vm[@]}"; do
  sib="$(cat "/sys/devices/system/cpu/cpu$c/topology/thread_siblings_list" 2>/dev/null || true)"
  for s in ${sib//,/ }; do
    [[ "$s" == *-* ]] && s="${s#*-}"
    [[ "$s" == "$c" ]] || irmaos="${irmaos:+$irmaos,}$s"
  done
done
# Nucleos de eficiencia: os que nao sao CPUs da VM nem irmaos delas.
ncpu="$(nproc --all)"
ecores=""
for (( c=0; c<ncpu; c++ )); do
  [[ ",$cpus_vm,$irmaos," == *",$c,"* ]] || ecores="${ecores:+$ecores,}$c"
done

temperatura() {
  local z h l
  # Preferencia: o sensor do pacote no coretemp ("Package id 0").
  for h in /sys/class/hwmon/hwmon*; do
    [[ "$(cat "$h/name" 2>/dev/null)" == "coretemp" ]] || continue
    for l in "$h"/temp*_label; do
      [[ "$(cat "$l" 2>/dev/null)" == Package* ]] || continue
      awk '{printf "%.1f", $1/1000}' "${l%_label}_input" 2>/dev/null && return 0
    done
  done
  for z in /sys/class/thermal/thermal_zone*; do
    [[ "$(cat "$z/type" 2>/dev/null)" == "x86_pkg_temp" ]] || continue
    awk '{printf "%.1f", $1/1000}' "$z/temp" 2>/dev/null && return 0
  done
  # Este notebook expoe o pacote como TCPU, nao como x86_pkg_temp.
  for z in /sys/class/thermal/thermal_zone*; do
    [[ "$(cat "$z/type" 2>/dev/null)" == "TCPU" ]] || continue
    awk '{printf "%.1f", $1/1000}' "$z/temp" 2>/dev/null && return 0
  done
  printf ''
}

freq_media_vm() {
  local soma=0 n=0 f c
  for c in "${lista_vm[@]}"; do
    f="$(cat "/sys/devices/system/cpu/cpu$c/cpufreq/scaling_cur_freq" 2>/dev/null || true)"
    [[ -n "$f" ]] || continue
    soma=$(( soma + f )); n=$(( n + 1 ))
  done
  (( n > 0 )) && awk -v s="$soma" -v n="$n" 'BEGIN{printf "%.0f", s/n/1000}'
}

# Le /proc/stat e devolve "cpuN ocupado total" por linha.
ler_stat() {
  awk '/^cpu[0-9]+ / {t=0; for(i=2;i<=NF;i++) t+=$i; ocioso=$5+$6; print $1, t-ocioso, t}' /proc/stat
}

cab="t_epoch,hora,temp_pkg_c,freq_vm_mhz,ocupacao_vm_pct,ocupacao_irmaos_pct,ocupacao_ecores_pct"
for (( c=0; c<ncpu; c++ )); do cab="$cab,cpu${c}_pct"; done
[[ -f "$dir/hospedeiro.csv" ]] || echo "$cab" > "$dir/hospedeiro.csv"
[[ -f "$dir/virtsync.csv" ]] || echo "t_epoch,hora,estado,offset_ns,catchup_pct" > "$dir/virtsync.csv"
{
  echo "# cpus_vm=$cpus_vm irmaos=$irmaos ecores=$ecores intervalo=${intervalo}s"
} >> "$dir/processos.txt"

parar=0
trap 'parar=1' TERM INT

anterior="$(ler_stat)"
n=0
while (( ! parar )); do
  sleep "$intervalo" & wait $! 2>/dev/null || true
  (( parar )) && break
  atual="$(ler_stat)"
  linha_cpus="$(awk -v vm=",$cpus_vm," -v ir=",$irmaos," -v ec=",$ecores," '
    NR==FNR { o[$1]=$2; t[$1]=$3; next }
    {
      id=substr($1,4); dt=$3-t[$1]; do_=$2-o[$1]
      p = (dt>0) ? 100*do_/dt : 0
      pct[id]=p; n++
      if (index(vm, "," id ",")) { sv+=p; nv++ }
      if (index(ir, "," id ",")) { si+=p; ni++ }
      if (index(ec, "," id ",")) { se+=p; ne++ }
    }
    END {
      printf "%.1f,%.1f,%.1f", (nv?sv/nv:0), (ni?si/ni:0), (ne?se/ne:0)
      for (i=0;i<n;i++) printf ",%.1f", pct[i]
    }' <(echo "$anterior") <(echo "$atual"))"
  anterior="$atual"
  echo "$(date +%s),$(date +%T),$(temperatura),$(freq_media_vm),$linha_cpus" >> "$dir/hospedeiro.csv"

  # VirtualSync a cada 15 s, aproximadamente.
  if (( n % (15 / intervalo > 0 ? 15 / intervalo : 1) == 0 )); then
    vs="$(VBoxManage debugvm "$vm" info clocks 2>/dev/null | grep -A1 '^VirtSync:' | tr '\n' ' ' || true)"
    estado="$(sed -nE 's/.*\) +([a-z -]+[a-z]) +offset.*/\1/p' <<< "$vs")"
    offset="$(sed -nE 's/.*offset +([0-9]+).*/\1/p' <<< "$vs")"
    taxa="$(sed -nE 's/.*catch-up rate +([0-9]+).*/\1/p' <<< "$vs")"
    echo "$(date +%s),$(date +%T),${estado:-indisponivel},${offset:-},${taxa:-}" >> "$dir/virtsync.csv"
  fi

  # Processos mais ativos a cada 60 s, aproximadamente.
  if (( n % (60 / intervalo > 0 ? 60 / intervalo : 1) == 0 )); then
    {
      echo "== $(date -Is)"
      top -b -n 2 -d 1 -w 160 2>/dev/null | awk '/^top -/{b++} b==2 && /^ *[0-9]+ /' | head -5
    } >> "$dir/processos.txt"
  fi
  n=$(( n + 1 ))
done
exit 0
