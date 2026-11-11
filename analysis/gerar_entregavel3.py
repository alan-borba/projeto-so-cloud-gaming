#!/usr/bin/env python3
"""Números, tabela e figura do piloto citados na Parte I do 3º Entregável.

Uso:
    python analysis/gerar_entregavel3.py

Lê a rodada válida do piloto, o primeiro piloto (só como evidência do
problema dos timers), a validação da VM repetida antes do piloto, os testes de
aceite e o diagnóstico dos timers. Grava:

- ``article/tabelas/piloto-macros.tex``: cada número citado no texto, como
  comando LaTeX;
- ``article/tabelas/piloto-resultados.tex``: tabela por configuração;
- ``article/figuras/piloto-latencia.pdf`` (e o PNG em ``analysis/figuras/``).

A unidade de análise é a repetição: cada execução é resumida antes de agregar
as três repetições de uma configuração, como em ``analise.estatistica``.

Este script existe porque ``make analisar`` grava ``desenho.tex`` e
``ambiente.tex`` com os mesmos nomes das tabelas de planejamento usadas na
Parte II; aqui todos os arquivos têm o prefixo ``piloto-``.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "analysis" / "src"))

from analise import estilo  # noqa: E402
from analise.carregar import ler_csv_com_cabecalho  # noqa: E402

RODADA = RAIZ / "data/raw/20261019-020425__piloto__g8885ce9__c9f9db5a7"
PILOTO1 = RAIZ / "data/raw/20261019-011838__piloto__g8885ce9__c9f9db5a7"
VALIDACAO = RAIZ / "data/validacao-vm/20261018-235608__vm-alan-e3/validacao.json"
DIAG = RAIZ / "data/diagnostico-timers-vm/20261019-notebook-alan"
COMMIT_ACEITE = "g8885ce9"

ORDEM_MIT = ["nenhuma", "afinidade", "isolamento", "cpu_max", "cpu_weight", "prioridade"]


# ---------------------------------------------------------------------------
# Formatação
# ---------------------------------------------------------------------------
def br(valor: float, casas: int = 2) -> str:
    """Número com vírgula decimal."""
    if valor is None or (isinstance(valor, float) and np.isnan(valor)):
        return "--"
    texto = f"{valor:.{casas}f}"
    if texto.startswith("-") and float(texto) == 0:
        texto = texto[1:]
    return texto.replace(".", ",")


def escapar(texto: str) -> str:
    trocas = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
              "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
              "^": r"\textasciicircum{}"}
    return "".join(trocas.get(c, c) for c in str(texto))


def percentil_posicao(v: list[float], p: float) -> float:
    v = sorted(v)
    return v[min(len(v) - 1, round(p / 100 * (len(v) - 1)))]


def virgula_eixo(x, _pos=None) -> str:
    return f"{x:g}".replace(".", ",")


# ---------------------------------------------------------------------------
# Leitura e resumo por execução
# ---------------------------------------------------------------------------
def resumir_execucao(rep: Path) -> tuple[dict, pd.DataFrame]:
    quadros, meta = ler_csv_com_cabecalho(rep / "quadros.csv")
    execucao = json.loads((rep / "execucao.json").read_text(encoding="utf-8"))
    med = quadros[quadros["aquecimento"] == 0].copy()
    periodo = float(meta["periodo_us"])
    med["latencia_ms"] = (periodo - med["folga_us"]) / 1000
    med["despertar_ms"] = (med["t_inicio_us"] - med["seq"] * periodo) / 1000
    descartados = int(med["descartados"].sum())
    slots = len(med) + descartados
    no_prazo = int((med["perdeu_prazo"] == 0).sum())
    metade = len(med) // 2
    fat = execucao["fatores"]
    linha = {
        "config_id": execucao["config_id"],
        "contencao": int(fat["contencao"]),
        "mitigacao": fat["mitigacao"],
        "repeticao": int(execucao["repeticao"]),
        "estado": execucao["resultado"]["estado"],
        "conferida": bool(execucao.get("mitigacao_conferida")),
        "politica": execucao.get("mitigacao_conferida", {}).get("servidor", ""),
        "iter_render": int(meta["iteracoes_render"]),
        "iter_encode": int(meta["iteracoes_encode"]),
        "iter_json": (execucao["calibracao"]["iteracoes_render"],
                      execucao["calibracao"]["iteracoes_encode"]),
        "quadros": len(med),
        "descartados": descartados,
        "slots": slots,
        "lat_media_ms": float(med["latencia_ms"].mean()),
        "lat_p99_ms": float(np.percentile(med["latencia_ms"], 99)),
        "lat_media_1a_metade_ms": float(med["latencia_ms"].iloc[:metade].mean()),
        "lat_media_2a_metade_ms": float(med["latencia_ms"].iloc[metade:].mean()),
        "perdidos_pct": 100.0 * float(med["perdeu_prazo"].mean()),
        "entregues_no_prazo_pct": 100.0 * no_prazo / slots,
        "espera_ms": float(med["espera_runqueue_us"].mean()) / 1000,
        "preempcoes": float(med["ctx_involuntario"].mean()),
        "cpu_quadro_ms": float(med["exec_cpu_us"].mean()) / 1000,
        "despertar_acima_2ms_pct": 100.0 * float((med["despertar_ms"] > 2).mean()),
    }
    cg = rep / "cgroup.csv"
    if cg.exists():
        dados, _ = ler_csv_com_cabecalho(cg)
        if len(dados) >= 2:
            # O amostrador grava o incremento de cada intervalo, não o acumulado:
            # cada linha cobre o tempo desde a amostra anterior.
            dt = float(dados["t_rel_s"].iloc[-1] - dados["t_rel_s"].iloc[0])
            uso = float(dados["usage_us"].iloc[1:].sum()) / 1e6
            per = float(dados["periodos"].iloc[1:].sum())
            est = float(dados["estrangulamentos"].iloc[1:].sum())
            linha["carga_cpus"] = uso / dt if dt > 0 else np.nan
            linha["estrangulados_pct"] = 100.0 * est / per if per > 0 else np.nan
    med = med.assign(contencao=linha["contencao"], mitigacao=linha["mitigacao"],
                     repeticao=linha["repeticao"])
    return linha, med[["contencao", "mitigacao", "repeticao", "latencia_ms"]]


def carregar(rodada: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    linhas, quadros = [], []
    for rep in sorted(rodada.glob("contencao-*/rep*")):
        if (rep / "quadros.csv").exists():
            linha, med = resumir_execucao(rep)
            linhas.append(linha)
            quadros.append(med)
    return pd.DataFrame(linhas), pd.concat(quadros, ignore_index=True)


def agregar(por_rep: pd.DataFrame) -> pd.DataFrame:
    colunas = ["lat_media_ms", "lat_p99_ms", "perdidos_pct", "entregues_no_prazo_pct",
               "espera_ms", "preempcoes", "cpu_quadro_ms"]
    agg = por_rep.groupby(["contencao", "mitigacao"])[colunas].mean().reset_index()
    agg["ordem"] = agg["mitigacao"].map(ORDEM_MIT.index)
    return agg.sort_values(["contencao", "ordem"]).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Tabela
# ---------------------------------------------------------------------------
def tabela_resultados(agg: pd.DataFrame, destino: Path) -> Path:
    linhas = [
        "% Gerado por analysis/gerar_entregavel3.py. Não editar à mão.",
        r"\begin{table}[H]",
        r"\centering",
        r"\caption{Resultados do piloto por configuração: média das \PilRepeticoes{} repetições de "
        r"cada métrica. Os prazos perdidos contam só os quadros produzidos; a entrega no "
        r"prazo divide os quadros produzidos no prazo pelo total de períodos da janela, "
        r"incluindo os descartados. Prazo: \PeriodoQuadroMs{}~ms.}",
        r"\label{tab:piloto-resultados}",
        r"\scriptsize",
        r"\begin{tabular}{llrrrrr}",
        r"\toprule",
        r" & & Média & p99 & Prazos & Entregues & Espera na fila \\",
        r"Contenção & Mitigação & (ms) & (ms) & perdidos (\%) & no prazo (\%) & "
        r"(ms/quadro) \\",
        r"\midrule",
    ]
    nivel_anterior = None
    for _, r in agg.iterrows():
        nivel = int(r["contencao"])
        if nivel_anterior is not None and nivel != nivel_anterior:
            linhas.append(r"\addlinespace")
        rotulo_nivel = (("0 (\\textit{baseline})" if nivel == 0 else str(nivel))
                        if nivel != nivel_anterior else "")
        nivel_anterior = nivel
        mit = "--" if nivel == 0 else escapar(estilo.rotulo(r["mitigacao"]))
        linhas.append(
            f"{rotulo_nivel} & {mit} & {br(r['lat_media_ms'])} & {br(r['lat_p99_ms'])} & "
            f"{br(r['perdidos_pct'], 1)} & {br(r['entregues_no_prazo_pct'], 1)} & "
            f"{br(r['espera_ms'], 2)} \\\\"
        )
    linhas += [r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return destino


# ---------------------------------------------------------------------------
# Figura
# ---------------------------------------------------------------------------
def figura_latencia(quadros: pd.DataFrame, prazo_ms: float, destino_pdf: Path,
                    destino_png: Path) -> None:
    estilo.aplicar()
    fig, eixos = plt.subplots(1, 2, figsize=(6.4, 3.3), sharey=True)
    base = np.sort(quadros.loc[quadros["contencao"] == 0, "latencia_ms"].to_numpy())
    for ax, nivel in zip(eixos, (4, 8), strict=True):
        y = np.arange(1, base.size + 1) / base.size * 100
        ax.plot(base, y, color=estilo.CINZA_CONTEXTO, linewidth=3.2,
                label="baseline, sem carga", zorder=1)
        for mit in ORDEM_MIT:
            v = quadros.loc[(quadros["contencao"] == nivel) & (quadros["mitigacao"] == mit),
                            "latencia_ms"].to_numpy()
            if v.size == 0:
                continue
            v = np.sort(v)
            ax.plot(v, np.arange(1, v.size + 1) / v.size * 100, color=estilo.cor_de(mit),
                    linestyle=estilo.traco_de(mit), linewidth=1.5, label=estilo.rotulo(mit),
                    zorder=2)
        ax.axvline(prazo_ms, color=estilo.TINTA_TENUE, linestyle=":", linewidth=1.0)
        ax.text(prazo_ms - 0.4, 50, f"prazo de {br(prazo_ms, 1)} ms", fontsize=7,
                rotation=90, ha="right", va="center", color=estilo.TINTA_SECUNDARIA)
        ax.set_xlim(8, 36)
        ax.set_ylim(0, 101)
        ax.xaxis.set_major_formatter(FuncFormatter(virgula_eixo))
        ax.set_title(f"({'a' if nivel == 4 else 'b'}) {nivel} processos concorrentes",
                     loc="left", fontsize=9, color=estilo.TINTA_PRIMARIA)
        ax.set_xlabel("Latência de quadro (ms)")
    eixos[0].set_ylabel("Quadros acumulados (%)")
    alcas, rotulos = eixos[0].get_legend_handles_labels()
    fig.legend(alcas, rotulos, loc="lower center", ncol=4, fontsize=7,
               bbox_to_anchor=(0.5, -0.09), handlelength=2.6)
    fig.tight_layout()
    destino_pdf.parent.mkdir(parents=True, exist_ok=True)
    destino_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destino_pdf, format="pdf")
    fig.savefig(destino_png, format="png")
    plt.close(fig)


# ---------------------------------------------------------------------------
# Macros
# ---------------------------------------------------------------------------
def horario(linha_log: str) -> datetime:
    return datetime.fromisoformat(linha_log.split(" ", 1)[0])


def tamanho_mib(diretorio: Path) -> float:
    total = sum(p.stat().st_size for p in diretorio.rglob("*") if p.is_file()
                and "analise" not in p.parts)
    return total / 2**20


def macros(por_rep: pd.DataFrame, agg: pd.DataFrame, rodada: Path, destino: Path) -> Path:
    m: dict[str, str] = {}
    desenho = json.loads((rodada / "desenho.json").read_text(encoding="utf-8"))
    config = (rodada / "configuracao.yaml").read_text(encoding="utf-8")

    def do_yaml(chave: str) -> str:
        return re.search(rf"^\s*{chave}:\s*(\S+)", config, re.M).group(1)

    m["PilRodada"] = rodada.name.split("__")[0]
    m["PilConfiguracoes"] = str(desenho["configuracoes"])
    m["PilRepeticoes"] = str(desenho["repeticoes"])
    m["PilExecucoes"] = str(desenho["execucoes"])
    m["PilDuracaoS"] = do_yaml("duracao_s")
    m["PilAquecimentoS"] = do_yaml("aquecimento_s")
    m["PilResfriamentoS"] = do_yaml("resfriamento_s")
    m["PilTentativas"] = do_yaml("tentativas")
    m["PilSemente"] = str(desenho["semente"])
    m["PilDuracaoEstimadaMin"] = br(float(desenho["duracao_estimada_min"]), 1)

    log = (rodada / "execucao.log").read_text(encoding="utf-8").splitlines()
    datadas = [linha for linha in log if re.match(r"^\d{4}-\d{2}-\d{2}T", linha)]
    inicio, fim = horario(datadas[0]), horario(datadas[-1])
    seg = int((fim - inicio).total_seconds())
    m["PilInicio"] = inicio.strftime("%H:%M")
    m["PilFim"] = fim.strftime("%H:%M")
    m["PilDuracaoReal"] = f"{seg // 60}~min {seg % 60}~s"
    m["PilNovasTentativas"] = str(sum(1 for linha in log if "repetindo (tentativa" in linha))
    m["PilTamanhoMiB"] = br(tamanho_mib(rodada), 1)

    m["PilExecucoesOk"] = str(int((por_rep["estado"] == "ok").sum()))
    m["PilMitigacaoConferida"] = str(int(por_rep["conferida"].sum()))
    pares = {(r, e) for r, e in zip(por_rep["iter_render"], por_rep["iter_encode"], strict=True)}
    pares |= set(por_rep["iter_json"])
    calib = json.loads((rodada / "calibracao.json").read_text(encoding="utf-8"))
    pares.add((calib["iteracoes_render"], calib["iteracoes_encode"]))
    m["PilParesIteracoes"] = str(len(pares))
    m["PilIterRender"] = str(calib["iteracoes_render"])
    m["PilIterEncode"] = str(calib["iteracoes_encode"])
    m["PilMsPorIterEncode"] = br(calib["encode_ms_medido"] / calib["iteracoes_encode"])
    # A calibração é única dentro da rodada, mas pode mudar entre rodadas com o
    # mesmo código: aceite e os dois pilotos.
    rodadas_mesmo_codigo = sorted((RAIZ / "data/raw").glob(f"*__{COMMIT_ACEITE}__*"))
    pares_rodadas = set()
    for d in rodadas_mesmo_codigo:
        arq = d / "calibracao.json"
        if arq.exists():
            c = json.loads(arq.read_text(encoding="utf-8"))
            pares_rodadas.add((c["iteracoes_render"], c["iteracoes_encode"]))
    m["PilRodadasCalibradas"] = str(len(rodadas_mesmo_codigo))
    m["PilParesEntreRodadas"] = str(len(pares_rodadas))
    m["PilCPUQuadroMin"] = br(por_rep["cpu_quadro_ms"].min())
    m["PilCPUQuadroMax"] = br(por_rep["cpu_quadro_ms"].max())

    base = por_rep[por_rep["contencao"] == 0]
    p99 = base["lat_p99_ms"]
    m["PilBasePnoveMin"] = br(p99.min())
    m["PilBasePnoveMax"] = br(p99.max())
    m["PilBaseCVPnove"] = br(100 * p99.std(ddof=1) / p99.mean(), 1)
    m["PilBaseMedia"] = br(base["lat_media_ms"].mean())
    m["PilBasePerdidos"] = br(base["perdidos_pct"].max(), 1)

    def cfg(nivel: int, mit: str) -> pd.Series:
        return agg[(agg["contencao"] == nivel) & (agg["mitigacao"] == mit)].iloc[0]

    def reps(nivel: int, mit: str) -> pd.DataFrame:
        return por_rep[(por_rep["contencao"] == nivel) & (por_rep["mitigacao"] == mit)]

    dois = agg[agg["contencao"] == 2]
    m["PilDoisMediaMin"] = br(dois["lat_media_ms"].min())
    m["PilDoisMediaMax"] = br(dois["lat_media_ms"].max())
    m["PilDoisPerdidosMax"] = br(por_rep[por_rep["contencao"] == 2]["perdidos_pct"].max(), 1)

    q = cfg(4, "nenhuma")
    m["PilQuatroMedia"] = br(q["lat_media_ms"])
    m["PilQuatroPerdidos"] = br(q["perdidos_pct"], 1)
    m["PilQuatroEntregues"] = br(q["entregues_no_prazo_pct"], 1)
    m["PilQuatroEspera"] = br(q["espera_ms"])
    m["PilQuatroPreempcoes"] = br(q["preempcoes"], 1)
    r4 = reps(4, "nenhuma")
    m["PilQuatroProduzidosPct"] = br(100 * (r4["quadros"] / r4["slots"]).mean(), 0)

    r8 = reps(8, "nenhuma")
    m["PilOitoDescartadosMin"] = str(int(r8["descartados"].min()))
    m["PilOitoDescartadosMax"] = str(int(r8["descartados"].max()))
    m["PilOitoQuadrosMin"] = str(int(r8["quadros"].min()))
    m["PilOitoQuadrosMax"] = str(int(r8["quadros"].max()))
    m["PilOitoPnoveMin"] = br(r8["lat_p99_ms"].min())
    m["PilOitoPnoveMax"] = br(r8["lat_p99_ms"].max())
    m["PilOitoMediaRepMin"] = br(r8["lat_media_ms"].min(), 1)
    m["PilOitoMediaRepMax"] = br(r8["lat_media_ms"].max(), 1)
    deriva = (r8["lat_media_2a_metade_ms"] - r8["lat_media_1a_metade_ms"]).abs().max()
    m["PilOitoDerivaMaxMs"] = br(deriva)
    m["PilOitoEspera"] = br(cfg(8, "nenhuma")["espera_ms"])

    eficazes = por_rep[(por_rep["contencao"] >= 4)]
    iso = eficazes[eficazes["mitigacao"] == "isolamento"]
    m["PilIsoPerdidosMax"] = br(iso["perdidos_pct"].max(), 1)
    m["PilIsoPnoveMax"] = br(agg[(agg["contencao"] >= 4) & (agg["mitigacao"] == "isolamento")]
                             ["lat_p99_ms"].max())
    prio = eficazes[eficazes["mitigacao"] == "prioridade"]
    m["PilPrioPerdidosMax"] = br(prio["perdidos_pct"].max(), 1)
    agg_prio = agg[(agg["contencao"] >= 4) & (agg["mitigacao"] == "prioridade")]
    m["PilPrioPnoveMin"] = br(agg_prio["lat_p99_ms"].min())
    m["PilPrioPnoveMax"] = br(agg_prio["lat_p99_ms"].max())
    todas_prio = por_rep[por_rep["mitigacao"] == "prioridade"]
    m["PilPrioExecucoes"] = str(len(todas_prio))
    m["PilPrioFIFO"] = str(int(todas_prio["politica"].str.contains("SCHED_FIFO").sum()))

    peso = eficazes[eficazes["mitigacao"] == "cpu_weight"]
    agg_peso = agg[(agg["contencao"] >= 4) & (agg["mitigacao"] == "cpu_weight")]
    m["PilPesoPerdidosMax"] = br(peso["perdidos_pct"].max(), 1)
    m["PilPesoPnoveMin"] = br(agg_peso["lat_p99_ms"].min())
    m["PilPesoPnoveMax"] = br(agg_peso["lat_p99_ms"].max())
    m["PilPesoEsperaMin"] = br(agg_peso["espera_ms"].min())
    m["PilPesoEsperaMax"] = br(agg_peso["espera_ms"].max())
    m["PilPesoCargaCPUsMin"] = br(peso["carga_cpus"].min())
    m["PilPesoCargaCPUsMax"] = br(peso["carga_cpus"].max())
    m["PilPesoExecucoes"] = str(len(por_rep[por_rep["mitigacao"] == "cpu_weight"]))

    cota = eficazes[eficazes["mitigacao"] == "cpu_max"]
    m["PilCotaCargaCPUsMin"] = br(cota["carga_cpus"].min())
    m["PilCotaCargaCPUsMax"] = br(cota["carga_cpus"].max())
    m["PilCotaEstranguladosMin"] = br(cota["estrangulados_pct"].min(), 0)
    for nivel, nome in ((4, "Quatro"), (8, "Oito")):
        r = reps(nivel, "cpu_max")
        m[f"PilCota{nome}PerdidosMin"] = br(r["perdidos_pct"].min(), 1)
        m[f"PilCota{nome}PerdidosMax"] = br(r["perdidos_pct"].max(), 1)
        m[f"PilCota{nome}Entregues"] = br(cfg(nivel, "cpu_max")["entregues_no_prazo_pct"], 1)

    afin = agg[(agg["contencao"] >= 4) & (agg["mitigacao"] == "afinidade")]
    m["PilAfinEntreguesMax"] = br(afin["entregues_no_prazo_pct"].max(), 1)

    # Validação da VM repetida antes do piloto.
    val = json.loads(VALIDACAO.read_text(encoding="utf-8"))
    m["PilValCriticos"] = str(val["resumo"]["criticos"])
    m["PilValCriticosOk"] = str(val["resumo"]["criticos_ok"])
    por_id = {i["id"]: i for i in val["itens"]}
    achado = re.search(r"uso efetivo ([\d.,]+) CPUs",
                       por_id.get("cpu_max_agregado", {}).get("evidencia", ""))
    if achado:
        m["PilValCotaCPUs"] = br(float(achado.group(1).replace(",", ".")))
    achado = re.search(r"recebeu ([\d.,]+)%",
                       por_id.get("cpu_weight_efeito", {}).get("evidencia", ""))
    if achado:
        m["PilValPesoPct"] = br(float(achado.group(1).replace(",", ".")), 1)

    # Testes de aceite com o código do piloto.
    aceite = [d for d in sorted((RAIZ / "data/raw").glob(f"*aceite*__{COMMIT_ACEITE}__*"))]
    estados = []
    for d in aceite:
        resumo = d / "resumo.csv"
        if resumo.exists():
            estados += pd.read_csv(resumo)["estado"].tolist()
    m["PilAceiteRodadas"] = str(len(aceite))
    m["PilAceiteExecucoes"] = str(len(estados))
    m["PilAceiteOk"] = str(sum(1 for e in estados if e == "ok"))

    # Primeiro piloto: sessão do VirtualBox com timers atrasados.
    p1, _ = carregar(PILOTO1)
    b1 = p1[p1["contencao"] == 0]
    m["PilUmBasePerdidos"] = br(b1["perdidos_pct"].mean(), 0)
    m["PilUmBaseDespertarPct"] = br(b1["despertar_acima_2ms_pct"].mean(), 0)
    m["PilUmExecucoesOk"] = str(int((p1["estado"] == "ok").sum()))
    m["PilBaseDespertarPct"] = br(base["despertar_acima_2ms_pct"].mean(), 1)

    # cgserver sozinho, na sessão ruim e numa sessão nova.
    for sessao, nome in (("sessao-do-piloto-1", "Ruim"), ("sessao-nova", "Boa")):
        q, meta = ler_csv_com_cabecalho(DIAG / "cgserver-sozinho" / sessao / "rep1/quadros.csv")
        q = q[q["aquecimento"] == 0]
        periodo = float(meta["periodo_us"])
        desp = ((q["t_inicio_us"] - q["seq"] * periodo) / 1000).tolist()
        m[f"PilDiag{nome}Perdidos"] = br(100 * float(q["perdeu_prazo"].mean()), 1)
        # Mesmo percentil por posição de analysis/atraso_despertar.py, que gerou
        # os números do LEIA-ME do diagnóstico.
        m[f"PilDiag{nome}DespertarPnove"] = br(percentil_posicao(desp, 99),
                                               0 if nome == "Ruim" else 2)
    vs = pd.read_csv(DIAG / "virtsync-piloto2.csv", comment="#")
    vs = vs[(vs["t_epoch"] >= inicio.timestamp()) & (vs["t_epoch"] <= fim.timestamp())]
    m["PilVirtSyncAmostras"] = str(len(vs))
    m["PilVirtSyncMaxMs"] = br(float(vs["offset_ns"].abs().max()) / 1e6, 2)

    try:
        commit = subprocess.run(["git", "-C", str(RAIZ), "rev-parse", "--short", "HEAD"],
                                capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        commit = "?"
    linhas = [f"% Gerado por analysis/gerar_entregavel3.py (commit {commit}). Não editar à mão.",
              f"% Rodada: {rodada.name}"]
    linhas += [rf"\newcommand{{\{k}}}{{{v}}}" for k, v in m.items()]
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return destino


def main() -> int:
    por_rep, quadros = carregar(RODADA)
    agg = agregar(por_rep)
    prazo_ms = 1000 / 60
    tabela_resultados(agg, RAIZ / "article/tabelas/piloto-resultados.tex")
    figura_latencia(quadros, prazo_ms, RAIZ / "article/figuras/piloto-latencia.pdf",
                    RAIZ / "analysis/figuras/piloto-latencia.png")
    macros(por_rep, agg, RODADA, RAIZ / "article/tabelas/piloto-macros.tex")
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(agg.drop(columns="ordem").round(3).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
