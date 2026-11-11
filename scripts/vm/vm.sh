#!/usr/bin/env bash
# ============================================================================
# vm.sh - cria e controla, a partir de um hospedeiro Linux, a maquina virtual
# VirtualBox onde o experimento roda.
#
# Uso:
#   vm.sh criar        baixa a imagem, cria a VM, sobe e espera o cloud-init
#   vm.sh provisionar  instala dependencias e configura o convidado
#   vm.sh iniciar      sobe a VM em modo headless e aplica a afinidade
#   vm.sh afinidade    restringe o processo da VM aos nucleos escolhidos
#   vm.sh parar        desliga o convidado pelo ACPI
#   vm.sh ssh [CMD]    abre um shell no convidado, ou executa CMD
#   vm.sh enviar-repo  copia este repositorio para ~/projeto-so no convidado
#   vm.sh sincronizar  leva os commits daqui ao ~/projeto-so do convidado (git)
#   vm.sh trazer DIR   copia DIR do convidado para o mesmo caminho aqui
#   vm.sh exportar ARQ limpa o convidado e exporta a VM em .ova
#   vm.sh estado       resumo da VM e da afinidade atual
#
# Por que uma imagem pronta, e nao a ISO do instalador: a imagem Fedora Cloud
# Base e o Fedora sem interface ja instalado, com o mesmo kernel e os mesmos
# pacotes do Fedora Server, e o cloud-init a configura no primeiro boot sem
# nenhum clique. A VM fica recriavel por um comando, que e o que o 5o
# Entregavel chama de documentacao para reproducao.
#
# Hospedeiro Windows: este script nao roda la. O caminho para Windows e
# importar o .ova gerado por `vm.sh exportar` (ver guia-entregavel-3.md).
#
# Todos os parametros abaixo podem ser sobrescritos pelo ambiente, por
# exemplo VM_CPUS=4 vm.sh criar.
# ============================================================================
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../lib/comum.sh"

# ---------------------------------------------------------------------------
# Parametros. Os valores reproduzem a VM descrita no 2o Entregavel: 6 vCPUs,
# 4 GiB, disco de 20 GiB, particao experimental nas vCPUs 0-3 e
# instrumentacao nas vCPUs 4-5.
# ---------------------------------------------------------------------------
VM_NOME="${VM_NOME:-projeto-so-fedora43}"
VM_CPUS="${VM_CPUS:-6}"
VM_MEMORIA_MB="${VM_MEMORIA_MB:-4096}"
VM_DISCO_MB="${VM_DISCO_MB:-20480}"
VM_PORTA_SSH="${VM_PORTA_SSH:-2222}"
VM_USUARIO="${VM_USUARIO:-so}"
VM_SENHA="${VM_SENHA:-projeto-so}"
VM_FUSO="${VM_FUSO:-America/Fortaleza}"

FEDORA_VERSAO="${FEDORA_VERSAO:-43}"
FEDORA_COMPILACAO="${FEDORA_COMPILACAO:-1.6}"
FEDORA_ESPELHO="${FEDORA_ESPELHO:-https://dl.fedoraproject.org/pub/fedora/linux/releases}"

# Nucleos do hospedeiro em que o processo da VM pode rodar. O padrao e um
# irmao SMT por nucleo de desempenho (0,2,4,6,8,10 no notebook do Alan): tira
# os nucleos de eficiencia e evita que duas vCPUs dividam o mesmo nucleo
# fisico. O VirtualBox nao fixa cada vCPU em um nucleo; so da para restringir
# o conjunto do processo inteiro, limitacao registrada como ameaca.
CPUS_HOSPEDEIRO="${CPUS_HOSPEDEIRO:-$(cpus_sem_smt "$(cpus_desempenho)")}"

DIR_MAQUINAS="$(VBoxManage list systemproperties 2>/dev/null | sed -n 's/^Default machine folder: *//p')"
[[ -n "$DIR_MAQUINAS" ]] || DIR_MAQUINAS="$HOME/VirtualBox VMs"
DIR_VM="$DIR_MAQUINAS/$VM_NOME"
DIR_IMAGEM="$DIR_VM/imagem"
DISCO="$DIR_VM/disco.vdi"
SEMENTE="$DIR_VM/cloud-init.iso"
CHAVE="$DIR_VM/chave_ssh"
CONSOLE="$DIR_VM/console-serial.log"

IMAGEM_NOME="Fedora-Cloud-Base-Generic-${FEDORA_VERSAO}-${FEDORA_COMPILACAO}.x86_64.qcow2"
CHECKSUM_NOME="Fedora-Cloud-${FEDORA_VERSAO}-${FEDORA_COMPILACAO}-x86_64-CHECKSUM"
URL_BASE="$FEDORA_ESPELHO/$FEDORA_VERSAO/Cloud/x86_64/images"

# A chave fica na pasta da VM, cujo caminho tem espaco ("VirtualBox VMs").
# Por isso ha tres formas das mesmas opcoes: vetor para ssh, vetor para scp
# (que usa -P para a porta) e texto com aspas para o -e do rsync.
_SSH_COMUNS=(-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null
             -o LogLevel=ERROR -o ConnectTimeout=5 -o ServerAliveInterval=15)
SSH_OPCOES=("${_SSH_COMUNS[@]}" -i "$CHAVE" -p "$VM_PORTA_SSH")
SCP_OPCOES=("${_SSH_COMUNS[@]}" -i "$CHAVE" -P "$VM_PORTA_SSH")
RSYNC_SSH="ssh ${_SSH_COMUNS[*]} -i '$CHAVE' -p $VM_PORTA_SSH"

# ---------------------------------------------------------------------------
vm_existe()  { VBoxManage showvminfo "$VM_NOME" >/dev/null 2>&1; }
vm_ligada()  { VBoxManage showvminfo "$VM_NOME" --machinereadable 2>/dev/null | grep -q '^VMState="running"'; }

# Pid do VBoxHeadless desta VM. Lancado por `vm.sh iniciar`, ele recebe o
# nome em --startvm; lancado pelo VBoxSVC (VBoxManage startvm ou a interface
# grafica), recebe o nome em --comment e o UUID em --startvm.
pid_vm() {
  local uuid
  uuid="$(VBoxManage showvminfo "$VM_NOME" --machinereadable 2>/dev/null | sed -n 's/^UUID="\(.*\)"$/\1/p')"
  pgrep -f "VBoxHeadless.*(--startvm|--comment) ($VM_NOME|${uuid:-sem-uuid})( |$)" | head -1 || true
}

no_convidado() { ssh "${SSH_OPCOES[@]}" "$VM_USUARIO@127.0.0.1" "$@"; }

esperar_ssh() {
  local limite_s="${1:-300}"
  log_info "aguardando o SSH do convidado (ate ${limite_s}s)"
  esperar_por "$limite_s" "no_convidado true >/dev/null 2>&1" \
    || morrer "o convidado nao respondeu ao SSH; veja $CONSOLE"
  log_ok "SSH do convidado respondendo em 127.0.0.1:$VM_PORTA_SSH"
}

# Confere a imagem pelo arquivo CHECKSUM, que vem assinado pelo projeto
# Fedora. A assinatura e verificada com a chave instalada no proprio sistema
# quando ela existe; sem ela, fica so a soma, e isso e avisado.
baixar_imagem() {
  mkdir -p "$DIR_IMAGEM"
  local imagem="$DIR_IMAGEM/$IMAGEM_NOME"
  local soma="$DIR_IMAGEM/$CHECKSUM_NOME"
  [[ -f "$soma" ]] || curl -sSfL -o "$soma" "$URL_BASE/$CHECKSUM_NOME"
  if [[ ! -f "$imagem" ]]; then
    log_info "baixando $IMAGEM_NOME"
    curl -sSfL -o "$imagem.parcial" "$URL_BASE/$IMAGEM_NOME"
    mv "$imagem.parcial" "$imagem"
  fi

  local chave_gpg="/etc/pki/rpm-gpg/RPM-GPG-KEY-fedora-${FEDORA_VERSAO}-primary"
  if [[ -f "$chave_gpg" ]] && tem_comando gpgv && tem_comando gpg; then
    local chaveiro="$DIR_IMAGEM/fedora.gpg"
    gpg --dearmor < "$chave_gpg" > "$chaveiro"
    gpgv --keyring "$chaveiro" "$soma" 2>/dev/null \
      || morrer "a assinatura de $CHECKSUM_NOME nao confere"
    log_ok "assinatura do arquivo CHECKSUM conferida"
  else
    log_aviso "sem a chave GPG do Fedora $FEDORA_VERSAO; conferindo so a soma SHA-256"
  fi
  (cd "$DIR_IMAGEM" && grep -E "^SHA256 \($IMAGEM_NOME\)" "$CHECKSUM_NOME" | sha256sum -c --status) \
    || morrer "a soma SHA-256 de $IMAGEM_NOME nao confere"
  log_ok "imagem conferida: $IMAGEM_NOME"
}

gerar_semente() {
  local dir_semente="$DIR_VM/cloud-init"
  mkdir -p "$dir_semente"
  [[ -f "$CHAVE" ]] || ssh-keygen -q -t ed25519 -N "" -C "$VM_NOME" -f "$CHAVE"
  local hash_senha
  hash_senha="$(openssl passwd -6 "$VM_SENHA")"

  cat > "$dir_semente/meta-data" <<EOF
instance-id: $VM_NOME-$(date +%Y%m%d%H%M%S)
local-hostname: $VM_NOME
EOF

  # Senha conhecida de proposito: a VM so aceita SSH em 127.0.0.1 do proprio
  # hospedeiro, e quem importar o .ova em outra maquina precisa entrar sem a
  # chave daqui. sudo sem senha porque o driver do experimento precisa de
  # privilegio sem interacao.
  cat > "$dir_semente/user-data" <<EOF
#cloud-config
hostname: $VM_NOME
timezone: $VM_FUSO
ssh_pwauth: true
users:
  - name: $VM_USUARIO
    gecos: Experimento de Sistemas Operacionais
    groups: [wheel]
    shell: /bin/bash
    sudo: "ALL=(ALL) NOPASSWD:ALL"
    lock_passwd: false
    passwd: "$hash_senha"
    ssh_authorized_keys:
      - $(cat "$CHAVE.pub")
EOF
  genisoimage -quiet -output "$SEMENTE" -volid cidata -joliet -rock \
    "$dir_semente/user-data" "$dir_semente/meta-data"
}

criar() {
  exigir_comando VBoxManage qemu-img genisoimage openssl ssh ssh-keygen curl sha256sum
  vm_existe && morrer "a VM $VM_NOME ja existe; use 'vm.sh iniciar' ou remova-a antes"

  baixar_imagem
  log_info "convertendo a imagem para VDI e ampliando o disco para ${VM_DISCO_MB} MiB"
  rm -f "$DISCO"
  qemu-img convert -O vdi "$DIR_IMAGEM/$IMAGEM_NOME" "$DISCO"
  VBoxManage modifymedium disk "$DISCO" --resize "$VM_DISCO_MB" >/dev/null
  gerar_semente

  log_info "registrando a VM $VM_NOME"
  VBoxManage createvm --name "$VM_NOME" --ostype Fedora_64 --register \
    --basefolder "$DIR_MAQUINAS" >/dev/null
  # Paravirtualizacao KVM: o convidado Linux usa kvm-clock como relogio, que
  # e mais estavel sob virtualizacao do que o TSC cru. Paginacao aninhada e
  # paginas grandes reduzem o custo de traducao de enderecos.
  VBoxManage modifyvm "$VM_NOME" \
    --cpus="$VM_CPUS" --memory="$VM_MEMORIA_MB" --vram=16 \
    --graphicscontroller=vmsvga --firmware=bios --ioapic=on --rtc-use-utc=on \
    --hwvirtex=on --nested-paging=on --large-pages=on --paravirt-provider=kvm \
    --audio-enabled=off --usb-ohci=off --usb-ehci=off --usb-xhci=off \
    --boot1=disk --boot2=none --boot3=none --boot4=none \
    --nic1=nat --nat-pf1="ssh,tcp,127.0.0.1,$VM_PORTA_SSH,,22" \
    --uart1 0x3F8 4 --uart-mode1 file "$CONSOLE" \
    --description="Projeto Final de SO (IFPB 2026.2, grupo 9): Fedora $FEDORA_VERSAO Cloud Base para o experimento de contencao de CPU em Cloud Gaming."
  VBoxManage storagectl "$VM_NOME" --name SATA --add sata --controller IntelAhci \
    --portcount 2 --hostiocache off
  VBoxManage storageattach "$VM_NOME" --storagectl SATA --port 0 --device 0 \
    --type hdd --medium "$DISCO" --nonrotational on --discard on
  VBoxManage storageattach "$VM_NOME" --storagectl SATA --port 1 --device 0 \
    --type dvddrive --medium "$SEMENTE"

  iniciar
  log_info "aguardando o cloud-init terminar"
  no_convidado "cloud-init status --wait" || log_aviso "o cloud-init terminou com aviso; veja 'vm.sh ssh cloud-init status --long'"

  # A imagem baixada so serve para criar a VM; apagar devolve cerca de 500 MB.
  rm -f "$DIR_IMAGEM/$IMAGEM_NOME"
  log_ok "VM $VM_NOME criada. Proximo passo: vm.sh provisionar"
}

iniciar() {
  vm_existe || morrer "a VM $VM_NOME nao existe; rode 'vm.sh criar'"
  # O VBoxHeadless e setuid root: depois de iniciado, um usuario comum nao
  # consegue mudar a afinidade dele (taskset devolve "operacao nao
  # permitida"). Mas a afinidade sobrevive ao exec, entao basta lancar o
  # VBoxHeadless ja dentro do taskset, em vez de pedir o inicio ao VBoxSVC
  # com VBoxManage startvm, cujo processo filho herdaria a afinidade do
  # servico.
  if ! vm_ligada; then
    setsid taskset -c "$CPUS_HOSPEDEIRO" VBoxHeadless --startvm "$VM_NOME" \
      > "$DIR_VM/vboxheadless.log" 2>&1 < /dev/null &
    esperar_por 30 vm_ligada || morrer "a VM nao subiu; veja $DIR_VM/vboxheadless.log"
    log_info "VM $VM_NOME iniciada em modo headless"
  fi
  afinidade
  esperar_ssh 300
}

# Confere a afinidade do processo da VM e tenta corrigi-la se estiver errada.
# O processo VBoxHeadless e novo a cada boot.
afinidade() {
  local pid
  pid="$(pid_vm)"
  [[ -n "$pid" ]] || { log_aviso "processo VBoxHeadless de $VM_NOME nao encontrado; afinidade nao conferida"; return 0; }
  local atual
  atual="$(taskset -pc "$pid" | sed 's/.*: //')"
  if [[ "$atual" == "$CPUS_HOSPEDEIRO" ]]; then
    log_ok "processo da VM (pid $pid) restrito as CPUs $atual do hospedeiro"
  elif taskset -a -pc "$CPUS_HOSPEDEIRO" "$pid" >/dev/null 2>&1; then
    log_ok "processo da VM (pid $pid, todas as threads) restrito as CPUs $CPUS_HOSPEDEIRO do hospedeiro"
  else
    log_aviso "a VM roda nas CPUs $atual e nao foi possivel restringi-la sem privilegio."
    log_aviso "  desligue e use 'vm.sh iniciar', ou rode: sudo taskset -a -pc $CPUS_HOSPEDEIRO $pid"
  fi
}

parar() {
  vm_ligada || { log_info "a VM ja esta desligada"; return 0; }
  VBoxManage controlvm "$VM_NOME" acpipowerbutton
  esperar_por 120 "! vm_ligada" || { log_aviso "sem resposta ao ACPI; desligando a forca"; VBoxManage controlvm "$VM_NOME" poweroff; }
  log_ok "VM desligada"
}

provisionar() {
  vm_ligada || iniciar
  scp "${SCP_OPCOES[@]}" -q "$RAIZ_PROJETO/scripts/vm/provisionar_convidado.sh" \
    "$VM_USUARIO@127.0.0.1:/tmp/provisionar_convidado.sh"
  no_convidado "sudo bash /tmp/provisionar_convidado.sh --usuario $VM_USUARIO"
  log_info "reiniciando o convidado para valer kernel, delegacao e limites novos"
  no_convidado "sudo systemctl reboot" || true
  sleep 10
  esperar_ssh 300
  no_convidado "uname -r; systemctl --user show -p DelegateControllers 2>/dev/null || true"
  log_ok "convidado provisionado"
}

# Copia so o que e fonte. Binarios, ambiente Python e dados brutos sao
# recriados no convidado por make setup e pelo proprio experimento.
enviar_repo() {
  exigir_comando rsync
  rsync -a --delete -e "$RSYNC_SSH" \
    --exclude .venv --exclude .ruff_cache --exclude __pycache__ \
    --exclude scripts/workload/bin --exclude data/raw --exclude data/validacao-vm \
    "$RAIZ_PROJETO/" "$VM_USUARIO@127.0.0.1:projeto-so/"
  log_ok "repositorio enviado para ~/projeto-so no convidado"
}

# Leva os commits deste repositorio para ~/projeto-so no convidado, por
# bundle e avanco rapido. Diferente de enviar-repo, preserva o .git do
# convidado e recusa se ele tiver mudancas locais ou historico divergente.
sincronizar() {
  local bundle
  bundle="$(mktemp -t sincronizar-XXXXXX.bundle)"
  git -C "$RAIZ_PROJETO" bundle create -q "$bundle" main
  scp "${SCP_OPCOES[@]}" -q "$bundle" "$VM_USUARIO@127.0.0.1:sincronizar.bundle"
  rm -f "$bundle"
  no_convidado 'set -e; cd ~/projeto-so
    ultima="$(cat data/raw/.ultima-rodada 2>/dev/null || true)"
    git checkout -q -- data/raw/.ultima-rodada 2>/dev/null || true
    test -z "$(git status --porcelain --untracked-files=no)" || { echo "mudancas locais no convidado" >&2; exit 1; }
    git fetch -q ~/sincronizar.bundle main
    git merge -q --ff-only FETCH_HEAD
    [ -n "$ultima" ] && echo "$ultima" > data/raw/.ultima-rodada
    rm -f ~/sincronizar.bundle
    make setup >/dev/null
    git log --oneline -1'
  log_ok "convidado sincronizado com $(git -C "$RAIZ_PROJETO" rev-parse --short HEAD)"
}

trazer() {
  local rel="${1:?informe o diretorio relativo a raiz do repositorio}"
  exigir_comando rsync
  mkdir -p "$RAIZ_PROJETO/$rel"
  rsync -a -e "$RSYNC_SSH" "$VM_USUARIO@127.0.0.1:projeto-so/$rel/" "$RAIZ_PROJETO/$rel/"
  log_ok "copiado do convidado: $rel"
}

# Deixa o convidado pronto para outra maquina: sem a chave SSH daqui, sem o
# repositorio (quem importa copia o seu) e com o cloud-init desligado para nao
# reconfigurar nada no primeiro boot. O espaco livre e devolvido por TRIM (o
# disco e anexado com discard), e nao preenchendo o convidado com zeros: isso
# faria o disco virtual crescer ate o tamanho maximo no hospedeiro.
exportar() {
  local destino="${1:?informe o arquivo .ova de destino}"
  vm_ligada || iniciar
  log_info "limpando o convidado antes da exportacao"
  no_convidado 'sudo touch /etc/cloud/cloud-init.disabled
                sudo dnf clean all >/dev/null
                rm -rf ~/projeto-so ~/.cache
                sync
                sudo fstrim -av >/dev/null 2>&1 || true
                rm -f ~/.ssh/authorized_keys ~/.bash_history' || true
  parar
  VBoxManage storageattach "$VM_NOME" --storagectl SATA --port 1 --device 0 --type dvddrive --medium none
  VBoxManage modifyvm "$VM_NOME" --uart1=off
  log_info "compactando o disco virtual"
  VBoxManage modifymedium disk "$DISCO" --compact >/dev/null
  rm -f "$destino"
  VBoxManage export "$VM_NOME" --output "$destino" --ovf20 --manifest \
    --vsys 0 --product "Projeto Final de SO - grupo 9" \
    --description "Fedora $FEDORA_VERSAO Cloud Base provisionado para o experimento. Usuario $VM_USUARIO, senha $VM_SENHA, SSH em 127.0.0.1:$VM_PORTA_SSH."
  log_ok "VM exportada em $destino ($(du -h "$destino" | cut -f1))"
  log_aviso "a VM daqui ficou sem a chave SSH; para voltar a usa-la, entre com a senha e rode:"
  log_aviso "  ssh-copy-id -i '$CHAVE.pub' -p $VM_PORTA_SSH $VM_USUARIO@127.0.0.1"
}

estado() {
  vm_existe || { log_info "a VM $VM_NOME nao existe"; return 0; }
  VBoxManage showvminfo "$VM_NOME" --machinereadable \
    | grep -E '^(name|VMState|cpus|memory|paravirtprovider|Forwarding\(0\))=' || true
  local p
  p="$(pid_vm)"
  [[ -n "$p" ]] && taskset -pc "$p"
  return 0
}

acao="${1:-}"; shift || true
case "$acao" in
  criar)        criar ;;
  provisionar)  provisionar ;;
  iniciar)      iniciar ;;
  afinidade)    afinidade ;;
  parar)        parar ;;
  ssh)          no_convidado "$@" ;;
  enviar-repo)  enviar_repo ;;
  sincronizar)  sincronizar ;;
  trazer)       trazer "$@" ;;
  exportar)     exportar "$@" ;;
  estado)       estado ;;
  *)            sed -n '2,32p' "$0"; exit 2 ;;
esac
