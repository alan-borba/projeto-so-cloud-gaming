#!/usr/bin/env bash
# ============================================================================
# executar_experimento.sh - driver da coleta.
#
# Uso:
#   executar_experimento.sh [--config ARQ] [--rotulo TXT] [--apenas FILTRO]
#                           [--sem-verificacao] [--simular]
#
#   --config    desenho experimental (padrao: config/experimento.yaml)
#   --rotulo    rotulo que entra no run_id (padrao: derivado do config)
#   --apenas    executa so as configuracoes que casam, ex.: contencao=4
#               ou contencao=4,mitigacao=isolamento
#   --sem-verificacao  pula o porteiro de ambiente (so para depuracao)
#   --simular   monta tudo e imprime os comandos, sem medir nada
#
# O que o driver garante, e que um laco improvisado nao garantiria:
#
#   1. Ordem sorteada com semente fixa, para que a deriva termica da maquina
#      nao se confunda com o efeito do tratamento.
#   2. Manifesto do ambiente antes e depois; a diferenca denuncia deriva.
#   3. Resfriamento e espera por temperatura entre repeticoes.
#   4. Conferencia de que a mitigacao realmente pegou, porque um perfil
#      silenciosamente inerte viraria "resultado".
#   5. Limpeza garantida: nenhuma carga concorrente ou coletor sobrevive ao
#      fim de uma repeticao, mesmo se ela falhar no meio.
#   6. Falha de uma repeticao nao derruba a rodada; fica registrada e a
#      execucao segue.
# ============================================================================
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/comum.sh"
source "$RAIZ_PROJETO/scripts/lib/isolamento.sh"

config="$DIR_CONFIG/experimento.yaml"
rotulo=""; filtro=""; verificar=1; simular=0

while (( $# )); do
  case "$1" in
    --config)          config="$2"; shift 2 ;;
    --rotulo)          rotulo="$2"; shift 2 ;;
    --apenas)          filtro="$2"; shift 2 ;;
    --sem-verificacao) verificar=0; shift ;;
    --simular)         simular=1; verificar=0; shift ;;
    -h|--ajuda)        sed -n '2,28p' "$0"; exit 0 ;;
    *) morrer "opcao desconhecida: $1" ;;
  esac
done

[[ -f "$config" ]] || morrer "configuracao nao encontrada: $config"
[[ -n "$rotulo" ]] || rotulo="$(basename "$config" .yaml)"

PY="$(python_projeto)"
[[ -x "$PY" || "$PY" == "python3" ]] || morrer "ambiente Python ausente; rode make setup"
"$PY" -c "import yaml" 2>/dev/null || morrer "pyyaml ausente no ambiente Python; rode make setup"

CGSERVER="$DIR_BIN/cgserver"
CGCLIENT="$DIR_BIN/cgclient"
[[ -x "$CGSERVER" ]] || morrer "$CGSERVER nao compilado; rode make setup"

# ---------------------------------------------------------------------------
# Leitura da configuracao. Um unico processo Python devolve todos os valores
# em formato de atribuicao shell, em vez de um processo por chave.
# ---------------------------------------------------------------------------
eval "$("$PY" - "$config" <<'PYEOF'
import sys, yaml, shlex
c = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))
w, r, cg, co, ex = (c.get(k, {}) for k in ("workload", "recursos", "carga", "coleta", "execucao"))
saida = {
    "CFG_PROJETO":      c.get("projeto", ""),
    "CFG_VERSAO":       c.get("versao_desenho", 0),
    "CFG_REPETICOES":   c.get("repeticoes", 1),
    "CFG_SEMENTE":      c.get("semente", 0),
    "W_FPS":            w.get("fps", 60),
    "W_TRABALHO_MS":    w.get("trabalho_ms", 10),
    "W_FRACAO_RENDER":  w.get("fracao_render", 0.6),
    "W_BUFFER_KIB":     w.get("buffer_kib", 4096),
    "W_DURACAO":        w.get("duracao_s", 60),
    "W_AQUECIMENTO":    w.get("aquecimento_s", 10),
    "W_UDP":            1 if w.get("udp", False) else 0,
    "W_PORTA":          w.get("porta", 9000),
    "R_PARTICAO":       r.get("particao_cpus", "auto:4"),
    "R_SERVIDOR":       r.get("cpus_servidor", "auto:metade-inicial"),
    "R_CARGA_ISOLADA":  r.get("cpus_carga_isolada", "auto:metade-final"),
    "C_TIPO":           cg.get("tipo", "cpu"),
    "C_MOTOR":          cg.get("motor", "auto"),
    "CO_INTERVALO":     co.get("intervalo_s", 0.2),
    "CO_PERF":          1 if co.get("perf", False) else 0,
    "E_RESFRIAMENTO":   ex.get("resfriamento_s", 0),
    "E_TEMP_MAX":       ex.get("temperatura_maxima_c", 200),
    "E_ESPERA_MAX":     ex.get("espera_maxima_s", 120),
    "E_TENTATIVAS":     ex.get("tentativas", 1),
}
for k, v in saida.items():
    print(f"{k}={shlex.quote(str(v))}")
PYEOF
)"

# ---------------------------------------------------------------------------
# Resolucao da topologia de CPU
#
# "auto:N" pede N nucleos fisicos de alto desempenho, um irmao logico por
# nucleo. Se a maquina nao tiver N, usa o que houver e avisa: melhor um
# experimento menor e honesto do que um numero inventado.
# ---------------------------------------------------------------------------
resolver_particao() {
  local spec="$1" disponiveis n
  disponiveis="$(cpus_sem_smt "$(cpus_desempenho)")"
  case "$spec" in
    auto:*)
      n="${spec#auto:}"
      local -a lista; IFS=',' read -ra lista <<< "$disponiveis"
      if (( ${#lista[@]} < n )); then
        log_aviso "pedidos $n nucleos, ha ${#lista[@]}; usando todos os disponiveis"
        n="${#lista[@]}"
      fi
      printf '%s' "$(IFS=,; echo "${lista[*]:0:n}")"
      ;;
    *) printf '%s' "$spec" ;;
  esac
}

metade() {
  local lista="$1" qual="$2"
  local -a a; IFS=',' read -ra a <<< "$lista"
  local meio=$(( ${#a[@]} / 2 ))
  (( meio < 1 )) && meio=1
  if [[ "$qual" == "inicial" ]]; then
    printf '%s' "$(IFS=,; echo "${a[*]:0:meio}")"
  else
    printf '%s' "$(IFS=,; echo "${a[*]:meio}")"
  fi
}

CPUS_PARTICAO="$(resolver_particao "$R_PARTICAO")"
case "$R_SERVIDOR" in
  auto:metade-inicial) CPUS_SERVIDOR="$(metade "$CPUS_PARTICAO" inicial)" ;;
  *)                   CPUS_SERVIDOR="$R_SERVIDOR" ;;
esac
case "$R_CARGA_ISOLADA" in
  auto:metade-final)   CPUS_CARGA_ISOLADA="$(metade "$CPUS_PARTICAO" final)" ;;
  *)                   CPUS_CARGA_ISOLADA="$R_CARGA_ISOLADA" ;;
esac
export CPUS_PARTICAO CPUS_SERVIDOR

# ---------------------------------------------------------------------------
# Preparacao da rodada
# ---------------------------------------------------------------------------
if (( verificar )); then
  "$DIR_SCRIPTS/setup/verificar_ambiente.sh" --config "$config" \
    || morrer "o ambiente nao esta apto para coleta; corrija os itens acima ou use --sem-verificacao"
fi

RUN_ID="$(gerar_run_id "$rotulo" "$config")"
export RUN_ID
# Em modo simulacao os artefatos vao para um diretorio temporario: uma corrida
# que nao mediu nada nao deve deixar rastro em data/raw.
if (( simular )); then
  DIR_RUN="$(mktemp -d -t simulacao-XXXXXX)"
  ao_sair "rm -rf '$DIR_RUN'"
else
  DIR_RUN="$DIR_DADOS_BRUTOS/$RUN_ID"
fi
mkdir -p "$DIR_RUN"
ARQUIVO_LOG="$DIR_RUN/execucao.log"
export ARQUIVO_LOG

secao "Rodada $RUN_ID"
log_info "projeto        : $CFG_PROJETO (desenho v$CFG_VERSAO)"
log_info "configuracao   : $config"
log_info "particao       : CPUs $CPUS_PARTICAO"
log_info "servidor       : CPUs $CPUS_SERVIDOR"
log_info "carga isolada  : CPUs $CPUS_CARGA_ISOLADA"
log_info "workload       : ${W_FPS} fps, ${W_TRABALHO_MS} ms de trabalho, ${W_DURACAO}s + ${W_AQUECIMENTO}s de aquecimento"
repo_sujo && log_aviso "a arvore do git tem mudancas nao comitadas; o run_id nao identifica o codigo com precisao"

cp "$config" "$DIR_RUN/configuracao.yaml"

PLANO="$DIR_RUN/plano.tsv"
"$PY" "$DIR_SCRIPTS/lib/expandir_plano.py" "$config" --saida "$PLANO" --resumo 2> >(tee "$DIR_RUN/desenho.json" >&2)

RESUMO="$DIR_RUN/resumo.csv"
echo "ordem,config_id,repeticao,contencao,mitigacao,estado,duracao_s,quadros,prazos_perdidos_pct,temp_inicial_c,temp_final_c,observacao" > "$RESUMO"

if (( simular == 0 )); then
  ROTULO_MANIFESTO="inicial" "$DIR_SCRIPTS/env/capturar_manifesto.sh" "$DIR_RUN/manifesto-inicial.json"
fi

# ---------------------------------------------------------------------------
# Utilitarios da rodada
# ---------------------------------------------------------------------------
temperatura_pacote() {
  local z t
  for z in /sys/class/thermal/thermal_zone*; do
    [[ "$(cat "$z/type" 2>/dev/null)" == "x86_pkg_temp" ]] || continue
    read -r t < "$z/temp" 2>/dev/null && { echo $(( t / 1000 )); return 0; }
  done
  echo 0
}

# Espera a maquina esfriar antes de comecar a proxima repeticao. Sem isso, as
# ultimas execucoes da rodada mediriam throttling termico em vez de contencao.
esperar_resfriar() {
  local limite="$E_TEMP_MAX" esperado=0 t
  t="$(temperatura_pacote)"
  (( t <= 0 )) && return 0
  while (( t > limite && esperado < E_ESPERA_MAX )); do
    (( esperado == 0 )) && log_aviso "pacote em ${t}C, acima do limite de ${limite}C; aguardando"
    sleep 5; esperado=$(( esperado + 5 )); t="$(temperatura_pacote)"
  done
  (( esperado > 0 )) && log_info "esfriou para ${t}C apos ${esperado}s"
  (( t > limite )) && log_aviso "seguindo com ${t}C, acima do limite; registre isso nas ameacas a validacao"
  return 0
}

# Carrega as variaveis de um perfil de mitigacao para o ambiente.
carregar_perfil() {
  local perfil="$1"
  # Declaracao separada de proposito: em bash com `set -u`, um `local`
  # com varios nomes declara todos antes de atribuir, e "$perfil" ainda
  # estaria sem valor aqui.
  local arq="$DIR_CONFIG/perfis/$perfil.yaml"
  local linha chave valor
  unset COTA_CARGA_PCT PESO_SERVIDOR PESO_CARGA NICE_CARGA NICE_SERVIDOR PRIO_RT_SERVIDOR
  [[ -f "$arq" ]] || morrer "perfil sem arquivo de parametros: $arq"
  while IFS= read -r linha; do
    [[ "$linha" =~ ^[[:space:]]*# ]] && continue
    [[ "$linha" =~ ^([A-Z_]+):[[:space:]]*(.*)$ ]] || continue
    chave="${BASH_REMATCH[1]}"; valor="${BASH_REMATCH[2]%%#*}"
    valor="${valor%"${valor##*[![:space:]]}"}"
    export "$chave=$valor"
  done < "$arq"
}

casa_filtro() {
  local contencao="$1" mitigacao="$2" par campo esperado
  [[ -z "$filtro" ]] && return 0
  IFS=',' read -ra pares <<< "$filtro"
  for par in "${pares[@]}"; do
    campo="${par%%=*}"; esperado="${par#*=}"
    case "$campo" in
      contencao) [[ "$contencao" == "$esperado" ]] || return 1 ;;
      mitigacao) [[ "$mitigacao" == "$esperado" ]] || return 1 ;;
      *) morrer "campo de filtro desconhecido: $campo" ;;
    esac
  done
  return 0
}

# ---------------------------------------------------------------------------
# Uma execucao
# ---------------------------------------------------------------------------
executar_uma() {
  local ordem="$1" config_id="$2" repeticao="$3" contencao="$4" mitigacao="$5"
  local dir="$DIR_RUN/$config_id/rep$repeticao"
  mkdir -p "$dir"

  local pidfile="$dir/carga.pid"
  local pid_servidor="" pid_cliente="" pid_amostrador=""
  local temp_ini temp_fim estado="ok" observacao=""
  local t_ini t_fim

  carregar_perfil "$mitigacao"

  # A carga so recebe um conjunto disjunto no perfil de isolamento; nos demais
  # ela divide a particao com o servidor.
  if [[ "$mitigacao" == "isolamento" ]]; then
    export CPUS_CARGA="$CPUS_CARGA_ISOLADA"
  else
    export CPUS_CARGA="$CPUS_PARTICAO"
  fi

  # Limpeza local desta execucao, registrada antes de subir qualquer coisa.
  local limpar_local="
    [[ -n \"\$pid_amostrador\" ]] && kill -TERM \$pid_amostrador 2>/dev/null
    [[ -f '$pidfile' ]] && '$DIR_SCRIPTS/workload/carga_concorrente.sh' parar --pidfile '$pidfile'
  "

  temp_ini="$(temperatura_pacote)"
  t_ini="$(agora_ns)"

  # --- carga concorrente ---------------------------------------------------
  if (( contencao > 0 )); then
    if ! "$DIR_SCRIPTS/workload/carga_concorrente.sh" iniciar \
          --tipo "$C_TIPO" --workers "$contencao" --motor "$C_MOTOR" \
          --perfil "$mitigacao" --pidfile "$pidfile"; then
      estado="falha"; observacao="carga concorrente nao subiu"
      echo "$ordem,$config_id,$repeticao,$contencao,$mitigacao,$estado,0,0,0,$temp_ini,$temp_ini,$observacao" >> "$RESUMO"
      return 1
    fi
  fi

  # --- cliente UDP ---------------------------------------------------------
  if (( W_UDP )) && [[ -x "$CGCLIENT" ]]; then
    "$CGCLIENT" --porta "$W_PORTA" \
                --duracao "$(awk -v a="$W_DURACAO" -v b="$W_AQUECIMENTO" 'BEGIN{print a+b+5}')" \
                --saida "$dir/entrega.csv" --rotulo "$config_id" --quiet &
    pid_cliente=$!
    sleep 0.2
  fi

  # --- servidor ------------------------------------------------------------
  montar_lancador servidor "$mitigacao"
  local -a lanc_servidor=("${LANCADOR[@]}")
  local -a cmd_servidor=(
    "$CGSERVER"
    --fps "$W_FPS" --trabalho-ms "$W_TRABALHO_MS" --fracao-render "$W_FRACAO_RENDER"
    --buffer-kib "$W_BUFFER_KIB" --duracao "$W_DURACAO" --aquecimento "$W_AQUECIMENTO"
    --saida "$dir/quadros.csv" --rotulo "$config_id" --quiet
  )
  (( W_UDP )) && cmd_servidor+=(--destino "127.0.0.1:$W_PORTA")

  log_info "[$ordem] $config_id rep$repeticao  ${lanc_servidor[*]:-sem prefixo}"

  "${lanc_servidor[@]}" "${cmd_servidor[@]}" &
  pid_servidor=$!

  # --- amostrador ----------------------------------------------------------
  # Sobe depois do servidor porque precisa do pid dele, e le o cgroup do
  # proprio servidor quando o perfil usa cgroup.
  # So faz sentido ler o cgroup quando o perfil cria um escopo proprio para o
  # servidor. Nos demais casos o pid vive no cgroup do driver, que contem
  # processos alheios ao experimento, e as metricas seriam de outra coisa.
  local cg_servidor=""
  if [[ "$mitigacao" == "cpu_weight" ]]; then
    aguardar_escopo_proprio "$pid_servidor" || true
    cg_servidor="$(cgroup_de_pid "$pid_servidor" 2>/dev/null || true)"
    [[ -d "$cg_servidor" ]] || cg_servidor=""
  fi
  "$DIR_SCRIPTS/collect/amostrador.sh" --saida-dir "$dir" --intervalo "$CO_INTERVALO" \
      --pid "$pid_servidor" --rotulo "$config_id" ${cg_servidor:+--cgroup "$cg_servidor"} &
  pid_amostrador=$!

  conferir_mitigacao "$pid_servidor" "$mitigacao" servidor || true

  # --- espera --------------------------------------------------------------
  if wait "$pid_servidor"; then :; else estado="falha"; observacao="cgserver saiu com erro"; fi
  pid_servidor=""

  kill -TERM "$pid_amostrador" 2>/dev/null || true
  wait "$pid_amostrador" 2>/dev/null || true
  pid_amostrador=""
  [[ -n "$pid_cliente" ]] && { kill -TERM "$pid_cliente" 2>/dev/null || true; wait "$pid_cliente" 2>/dev/null || true; }
  (( contencao > 0 )) && "$DIR_SCRIPTS/workload/carga_concorrente.sh" parar --pidfile "$pidfile" || true

  t_fim="$(agora_ns)"
  temp_fim="$(temperatura_pacote)"

  # --- metadados e resumo --------------------------------------------------
  local quadros=0 perdidos_pct=0
  if [[ -f "$dir/quadros.csv" ]]; then
    quadros="$(grep -vc '^#' "$dir/quadros.csv" 2>/dev/null || echo 0)"
    quadros=$(( quadros > 0 ? quadros - 1 : 0 ))
    perdidos_pct="$(awk -F, '!/^#/ && NR>1 && $14==0 { n++; p += $13 } END { if (n) printf "%.2f", 100*p/n; else print 0 }' "$dir/quadros.csv")"
  fi
  (( quadros == 0 )) && { estado="falha"; observacao="${observacao:-nenhum quadro gravado}"; }

  jq -n \
    --argjson ordem "$ordem" --arg config_id "$config_id" --argjson repeticao "$repeticao" \
    --argjson contencao "$contencao" --arg mitigacao "$mitigacao" \
    --arg particao "$CPUS_PARTICAO" --arg cpus_servidor "$CPUS_SERVIDOR" --arg cpus_carga "$CPUS_CARGA" \
    --arg lancador "${lanc_servidor[*]:-nenhum}" --arg estado "$estado" \
    --arg duracao "$(duracao_humana "$t_ini" "$t_fim")" \
    --argjson temp_inicial "$temp_ini" --argjson temp_final "$temp_fim" \
    --argjson quadros "$quadros" --arg prazos_perdidos_pct "$perdidos_pct" \
    --arg perfil_cota "${COTA_CARGA_PCT:-}" --arg perfil_peso_srv "${PESO_SERVIDOR:-}" \
    --arg perfil_peso_carga "${PESO_CARGA:-}" --arg observacao "$observacao" \
    '{ordem:$ordem, config_id:$config_id, repeticao:$repeticao,
      fatores:{contencao:$contencao, mitigacao:$mitigacao},
      cpus:{particao:$particao, servidor:$cpus_servidor, carga:$cpus_carga},
      lancador:$lancador,
      perfil:{cota_carga_pct:$perfil_cota, peso_servidor:$perfil_peso_srv, peso_carga:$perfil_peso_carga},
      resultado:{estado:$estado, duracao:$duracao, quadros:$quadros,
                 prazos_perdidos_pct:$prazos_perdidos_pct,
                 temperatura_inicial_c:$temp_inicial, temperatura_final_c:$temp_final,
                 observacao:$observacao}}' > "$dir/execucao.json"

  echo "$ordem,$config_id,$repeticao,$contencao,$mitigacao,$estado,$(( ($(agora_ns) - t_ini) / 1000000000 )),$quadros,$perdidos_pct,$temp_ini,$temp_fim,$observacao" >> "$RESUMO"

  [[ "$estado" == "ok" ]] || return 1
  return 0
}

# ---------------------------------------------------------------------------
# Laco principal
# ---------------------------------------------------------------------------
total=0; feitas=0; falhas=0; puladas=0
t_rodada_ini="$(agora_ns)"

while IFS=$'\t' read -r ordem config_id repeticao contencao mitigacao; do
  [[ "$ordem" == "ordem" ]] && continue
  total=$(( total + 1 ))

  if ! casa_filtro "$contencao" "$mitigacao"; then
    puladas=$(( puladas + 1 )); continue
  fi

  if (( simular )); then
    carregar_perfil "$mitigacao"
    export CPUS_CARGA="$([[ "$mitigacao" == isolamento ]] && echo "$CPUS_CARGA_ISOLADA" || echo "$CPUS_PARTICAO")"
    montar_lancador servidor "$mitigacao"
    printf '%3s  %-40s rep%-3s servidor: %s\n' "$ordem" "$config_id" "$repeticao" "${LANCADOR[*]:-sem prefixo}"
    montar_lancador carga "$mitigacao"
    printf '     %-40s        carga   : %s x%s\n' "" "${LANCADOR[*]:-sem prefixo}" "$contencao"
    feitas=$(( feitas + 1 ))
    continue
  fi

  (( feitas + falhas > 0 )) && { log_debug "resfriando ${E_RESFRIAMENTO}s"; sleep "$E_RESFRIAMENTO"; }
  esperar_resfriar

  tentativa=1
  until executar_uma "$ordem" "$config_id" "$repeticao" "$contencao" "$mitigacao"; do
    if (( tentativa >= E_TENTATIVAS )); then
      log_erro "[$ordem] $config_id rep$repeticao falhou apos $tentativa tentativa(s)"
      falhas=$(( falhas + 1 ))
      break
    fi
    tentativa=$(( tentativa + 1 ))
    log_aviso "[$ordem] repetindo (tentativa $tentativa de $E_TENTATIVAS)"
    sleep 3
  done
  [[ "$tentativa" -le "$E_TENTATIVAS" ]] && grep -q ",ok," <<< "$(tail -1 "$RESUMO")" && feitas=$(( feitas + 1 )) || true
done < "$PLANO"

if (( simular == 0 )); then
  ROTULO_MANIFESTO="final" "$DIR_SCRIPTS/env/capturar_manifesto.sh" "$DIR_RUN/manifesto-final.json"
fi

secao "Rodada concluida"
log_info "execucoes no plano : $total"
log_info "executadas         : $feitas"
(( puladas > 0 )) && log_info "puladas pelo filtro: $puladas"
(( falhas  > 0 )) && log_aviso "com falha          : $falhas"
log_info "tempo total        : $(duracao_humana "$t_rodada_ini" "$(agora_ns)")"
log_ok   "dados em $DIR_RUN"

if (( simular == 0 )); then
  # A deriva do ambiente entre o inicio e o fim vira material para a secao de
  # ameacas a validacao, entao e melhor ve-la agora do que descobrir depois.
  if ! diff -q <(jq -S 'del(.meta, .estado)' "$DIR_RUN/manifesto-inicial.json") \
                <(jq -S 'del(.meta, .estado)' "$DIR_RUN/manifesto-final.json") >/dev/null 2>&1; then
    log_aviso "o ambiente mudou durante a rodada; compare os manifestos:"
    log_aviso "  diff <(jq -S . '$DIR_RUN/manifesto-inicial.json') <(jq -S . '$DIR_RUN/manifesto-final.json')"
  fi
  echo "$RUN_ID" > "$DIR_DADOS_BRUTOS/.ultima-rodada"
  log_info "analise: make analisar"
fi
