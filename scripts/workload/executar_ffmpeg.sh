#!/usr/bin/env bash
# ============================================================================
# executar_ffmpeg.sh - variante realista do workload, com codificacao de video.
#
# Uso:
#   executar_ffmpeg.sh --saida-dir DIR [--duracao 60] [--fps 60]
#                      [--resolucao 1920x1080] [--bitrate 8M] [--porta 9100]
#
# Papel no projeto: validacao externa. O cgserver e um modelo do laco de um
# servidor de Cloud Gaming, com custo de quadro calibrado e deterministico, o
# que da controle experimental. A objecao natural e que o resultado seja um
# artefato do modelo. Esta variante responde a objecao rodando uma codificacao
# H.264 de verdade, em baixa latencia, sob a mesma perturbacao e as mesmas
# mitigacoes. Se as duas concordarem na direcao do efeito, a conclusao para de
# depender do simulador.
#
# A fonte de video e sintetica (testsrc2 do libavfilter), entao nao ha arquivo
# de midia para versionar e o conteudo e identico entre execucoes, o que
# elimina o conteudo como variavel.
#
# Codificador: openh264. Esta maquina nao tem os repositorios RPM Fusion, logo
# nao tem libx264; o openh264 vem do repositorio da Cisco e ja esta disponivel.
# A escolha do codificador e uma variavel de controle e vai para o artigo.
# ============================================================================
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../lib/comum.sh"

saida_dir=""; duracao=60; fps=60; resolucao="1920x1080"; bitrate="8M"
porta=9100; rotulo=""; intervalo_progresso="0.1"

while (( $# )); do
  case "$1" in
    --saida-dir)  saida_dir="$2"; shift 2 ;;
    --duracao)    duracao="$2"; shift 2 ;;
    --fps)        fps="$2"; shift 2 ;;
    --resolucao)  resolucao="$2"; shift 2 ;;
    --bitrate)    bitrate="$2"; shift 2 ;;
    --porta)      porta="$2"; shift 2 ;;
    --rotulo)     rotulo="$2"; shift 2 ;;
    -h|--ajuda)   sed -n '2,25p' "$0"; exit 0 ;;
    *) morrer "opcao desconhecida: $1" ;;
  esac
done
[[ -n "$saida_dir" ]] || morrer "--saida-dir e obrigatorio"
exigir_comando ffmpeg
mkdir -p "$saida_dir"

progresso="$saida_dir/ffmpeg-progresso.txt"
saida_csv="$saida_dir/ffmpeg-quadros.csv"
log_ffmpeg="$saida_dir/ffmpeg.log"

codificador="libopenh264"
ffmpeg -hide_banner -encoders 2>/dev/null | grep -q ' libx264 ' && codificador="libx264"
log_info "codificador escolhido: $codificador"

# -re faz o ffmpeg ler a fonte em tempo real, na taxa nominal. Sem isso ele
# codificaria o mais rapido possivel e mediria vazao, nao capacidade de manter
# a taxa de quadros sob contencao, que e a pergunta deste projeto.
cmd=(
  ffmpeg -hide_banner -loglevel warning -nostdin -y
  -re -f lavfi -i "testsrc2=size=$resolucao:rate=$fps"
  -t "$duracao"
  -c:v "$codificador" -b:v "$bitrate"
  -progress "$progresso" -stats_period "$intervalo_progresso"
)
if [[ "$codificador" == "libx264" ]]; then
  cmd+=(-preset ultrafast -tune zerolatency)
else
  # openh264 nao tem presets; a baixa latencia vem de desligar o buffer de
  # reordenacao e usar apenas quadros I e P.
  cmd+=(-profile:v baseline -slices 1 -max_delay 0 -bf 0)
fi
cmd+=(-f mpegts "udp://127.0.0.1:$porta?pkt_size=1316&overrun_nonfatal=1")

log_info "codificando ${resolucao} a ${fps} fps por ${duracao}s -> udp://127.0.0.1:$porta"
inicio="$(agora_ns)"
"${cmd[@]}" >"$log_ffmpeg" 2>&1 &
pid=$!
ao_sair "matar_arvore $pid"
wait "$pid" && estado="ok" || estado="falha"
fim="$(agora_ns)"

# ---------------------------------------------------------------------------
# O arquivo de progresso traz blocos chave=valor terminados por "progress=".
# Cada bloco vira uma linha do CSV, com a taxa instantanea calculada entre
# blocos consecutivos. E a serie temporal que mostra a queda de taxa sob
# contencao, analoga a queda de FPS do servidor sintetico.
# ---------------------------------------------------------------------------
{
  echo "# gerador=ffmpeg"
  echo "# rotulo=$rotulo"
  echo "# codificador=$codificador"
  echo "# resolucao=$resolucao"
  echo "# fps_alvo=$fps"
  echo "# bitrate=$bitrate"
  echo "# duracao_s=$duracao"
  echo "# estado=$estado"
  echo "t_rel_s,quadros,fps_instantaneo,velocidade,quadros_perdidos,bitrate_kbps"
} > "$saida_csv"

awk -v intervalo="$intervalo_progresso" '
  /^frame=/            { f = substr($0, 7) + 0 }
  /^drop_frames=/      { d = substr($0, 13) + 0 }
  /^out_time_us=/      { t = substr($0, 13) / 1e6 }
  /^speed=/            { s = substr($0, 7) + 0 }
  /^bitrate=/          { b = substr($0, 9) + 0 }
  /^progress=/ {
    if (t_ant != "" && t > t_ant) fps_inst = (f - f_ant) / (t - t_ant); else fps_inst = 0
    printf "%.3f,%d,%.2f,%.3f,%d,%.1f\n", t, f, fps_inst, s, d, b
    t_ant = t; f_ant = f
  }
' "$progresso" >> "$saida_csv" 2>/dev/null || log_aviso "nao foi possivel interpretar o progresso do ffmpeg"

linhas="$(grep -vc '^#' "$saida_csv" || echo 0)"
log_info "estado=$estado, $(( linhas - 1 )) amostras, duracao $(duracao_humana "$inicio" "$fim")"
[[ "$estado" == "ok" ]] || { log_erro "ffmpeg falhou; veja $log_ffmpeg"; exit 1; }
log_ok "resultado em $saida_csv"
