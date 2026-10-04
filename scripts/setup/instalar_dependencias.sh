#!/usr/bin/env bash
# ============================================================================
# instalar_dependencias.sh - instala as ferramentas de medicao.
#
# Uso: scripts/setup/instalar_dependencias.sh [--sim]
#      --sim  mostra o que seria instalado, sem instalar nada
#
# Pede a senha do sudo uma vez. E o unico script do projeto que modifica o
# sistema instalando pacotes; todo o resto roda sem privilegio.
#
# Detecta o gerenciador de pacotes, entao funciona tambem se a coleta definitiva
# acontecer em uma maquina virtual Debian ou Ubuntu, o que ainda esta em aberto.
# ============================================================================
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../lib/comum.sh"

simular=0
[[ "${1:-}" == "--sim" ]] && simular=1

# Obrigatorias para o experimento rodar; opcionais enriquecem as metricas.
declare -A PACOTES_FEDORA=(
  [obrigatorio]="gcc make jq util-linux"
  [medicao]="sysstat stress-ng perf numactl"
  [opcional]="fio bpftrace hyperfine ffmpeg-free"
)
declare -A PACOTES_DEBIAN=(
  [obrigatorio]="gcc make jq util-linux"
  [medicao]="sysstat stress-ng linux-tools-generic numactl"
  [opcional]="fio bpftrace hyperfine ffmpeg"
)

if tem_comando dnf; then
  gerenciador="dnf"; instalar=(sudo dnf install -y)
  declare -n PACOTES=PACOTES_FEDORA
elif tem_comando apt-get; then
  gerenciador="apt"; instalar=(sudo apt-get install -y)
  declare -n PACOTES=PACOTES_DEBIAN
  (( simular )) || sudo apt-get update -qq
else
  morrer "gerenciador de pacotes nao reconhecido; instale manualmente: gcc make jq sysstat stress-ng perf"
fi

secao "Instalacao de dependencias ($gerenciador)"

# `uv` gerencia o ambiente Python e nao vem dos repositorios da distribuicao.
if ! tem_comando uv; then
  log_aviso "uv ausente. Instale com: curl -LsSf https://astral.sh/uv/install.sh | sh"
fi

total_faltando=()
for grupo in obrigatorio medicao opcional; do
  faltando=()
  for pkg in ${PACOTES[$grupo]}; do
    # O nome do pacote nem sempre e o nome do binario; testa os dois.
    binario="$pkg"
    case "$pkg" in
      sysstat) binario="pidstat" ;;
      util-linux) binario="taskset" ;;
      linux-tools-generic|perf) binario="perf" ;;
      ffmpeg-free) binario="ffmpeg" ;;
    esac
    tem_comando "$binario" || faltando+=("$pkg")
  done
  if (( ${#faltando[@]} )); then
    printf '  %-12s a instalar: %s\n' "$grupo" "${faltando[*]}"
    total_faltando+=("${faltando[@]}")
  else
    printf '  %-12s ja completo\n' "$grupo"
  fi
done

if (( ${#total_faltando[@]} == 0 )); then
  log_ok "todas as dependencias ja estao presentes"
  exit 0
fi

if (( simular )); then
  log_info "modo simulacao; comando que seria executado:"
  printf '  %s %s\n' "${instalar[*]}" "${total_faltando[*]}"
  exit 0
fi

# Espaco em disco: instalar com o sistema de arquivos cheio deixa a maquina em
# estado ruim e ainda estraga a coleta.
livre="$(espaco_livre_mib /)"
(( livre < 1024 )) && morrer "apenas ${livre} MiB livres em /; libere espaco antes de instalar"

log_info "instalando: ${total_faltando[*]}"
"${instalar[@]}" "${total_faltando[@]}" || log_aviso "alguns pacotes falharam; rode com --sim para ver a lista"

secao "Resultado"
for c in gcc make jq taskset pidstat stress-ng perf ffmpeg; do
  tem_comando "$c" && printf '  ok   %s\n' "$c" || printf '  ausente %s\n' "$c"
done
log_info "proximo passo: make setup && make verificar"
