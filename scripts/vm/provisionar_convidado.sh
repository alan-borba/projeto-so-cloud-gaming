#!/usr/bin/env bash
# ============================================================================
# provisionar_convidado.sh - prepara o Fedora convidado para o experimento.
#
# Uso (dentro da VM, como root):
#   sudo bash provisionar_convidado.sh [--usuario so] [--sem-atualizar]
#
# Roda sozinho, copiado para /tmp por `vm.sh provisionar`, antes de o
# repositorio existir no convidado. Por isso nao usa scripts/lib/comum.sh.
#
# O que faz, e por que:
#
#   1. Atualiza o sistema e instala as ferramentas do experimento. A
#      atualizacao traz o kernel atual do Fedora, o mesmo ramo do hospedeiro.
#   2. Delega ao gerenciador de usuario os controladores cpu, cpuset, io,
#      memory e pids. No Fedora padrao o cpuset NAO e delegado, e
#      `systemd-run --user -p AllowedCPUs=...` aceita a opcao sem aplica-la,
#      em silencio. Delegar aqui remove essa armadilha dentro da VM.
#   3. Libera SCHED_FIFO e nice negativo para o usuario do experimento, que o
#      perfil de prioridade usa.
#   4. Desliga temporizadores que acordam sozinhos e geram carga alheia
#      durante a medicao (atualizacao de cache do dnf, limpeza de arquivos).
#
# Nao liga kernel.sched_schedstats: a espera na fila em /proc/<pid>/schedstat
# e mantida pelo kernel mesmo com o sysctl em 0 (CONFIG_SCHED_INFO), e
# validar_convidado.sh confere isso.
# ============================================================================
set -Eeuo pipefail

usuario="so"; atualizar=1
while (( $# )); do
  case "$1" in
    --usuario)        usuario="$2"; shift 2 ;;
    --sem-atualizar)  atualizar=0; shift ;;
    *) echo "opcao desconhecida: $1" >&2; exit 2 ;;
  esac
done

[[ $EUID -eq 0 ]] || { echo "rode como root (sudo)" >&2; exit 1; }
id "$usuario" >/dev/null 2>&1 || { echo "usuario $usuario nao existe" >&2; exit 1; }

passo() { printf '\n== %s\n' "$*"; }

passo "Pacotes"
(( atualizar )) && dnf -y -q upgrade --refresh
# stress-ng e a carga concorrente; sysstat e perf sao metricas complementares;
# tmux deixa a rodada viva se a conexao SSH cair; dos2unix corrige scripts
# editados no Windows.
dnf -y -q install \
  gcc make jq git rsync tar unzip which findutils procps-ng util-linux \
  python3 uv stress-ng sysstat perf tmux dos2unix bc
dnf -y -q clean all

passo "Delegacao de controladores ao usuario"
mkdir -p /etc/systemd/system/user@.service.d
cat > /etc/systemd/system/user@.service.d/delegar-projeto-so.conf <<'EOF'
# Projeto Final de SO: entrega ao systemd --user os controladores que os
# perfis de mitigacao usam. Sem cpuset aqui, AllowedCPUs seria ignorado.
[Service]
Delegate=cpu cpuset io memory pids
EOF
systemctl daemon-reload

passo "Limites de prioridade para $usuario"
cat > /etc/security/limits.d/90-projeto-so.conf <<EOF
# Projeto Final de SO: permite SCHED_FIFO (chrt -f) e nice negativo ao
# usuario do experimento, sem precisar de sudo no driver.
$usuario  -  rtprio  99
$usuario  -  nice    -20
EOF

passo "Temporizadores que geram carga alheia"
for t in dnf-makecache.timer fstrim.timer systemd-tmpfiles-clean.timer raid-check.timer; do
  systemctl disable --now "$t" >/dev/null 2>&1 || true
done

passo "Resumo"
printf 'kernel instalado mais recente: %s\n' "$(rpm -q --last kernel-core | head -1 | cut -d' ' -f1)"
printf 'stress-ng: %s\n' "$(stress-ng --version 2>/dev/null | head -1)"
printf 'gcc: %s\n' "$(gcc --version | head -1)"
printf 'python3: %s | uv: %s\n' "$(python3 --version 2>&1)" "$(uv --version 2>&1)"
echo "provisionamento concluido; reinicie o convidado para valer o kernel novo e a delegacao"
