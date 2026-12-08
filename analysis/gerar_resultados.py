#!/usr/bin/env python3
"""Resultados da coleta definitiva: tabelas, figuras e macros do artigo.

Uso:
    .venv/bin/python analysis/gerar_resultados.py RODADA [RODADA ...]
        [--artigo DIR] [--processados DIR]

RODADA é um diretório em data/raw (ou só o RUN_ID). Com mais de uma rodada,
vale para cada configuração e repetição a execução ``ok`` mais recente, o que
permite completar uma rodada interrompida com uma rodada complementar.

Grava, com o prefixo ``resultados-`` para não colidir com as tabelas de
planejamento:

- ``article/tabelas/resultados-macros.tex``: cada número citado no texto;
- ``article/tabelas/resultados-{desempenho,mecanismo,testes}.tex``;
- ``article/figuras/resultados-*.pdf`` (e PNG em ``analysis/figuras/``);
- ``data/processed/<rodada>/``: os CSVs de cada etapa, para conferência.

O plano de análise está em ``analise.inferencia`` e foi fixado antes da coleta.
"""

from __future__ import annotations

import argparse
import json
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
from analise import inferencia as inf  # noqa: E402
from analise.resumo_execucao import (  # noqa: E402
    LIMITE_DESPERTAR_P99_MS,
    TOLERANCIA_CPU_QUADRO,
    carregar_execucoes,
    marcar_sentinela,
)
from analise.resumo_execucao import ORDEM_MITIGACAO as ORDEM_TODAS  # noqa: E402

# Só as seis mitigações do desenho da coleta definitiva; a cota de 10 ms do
# teste complementar tem gerador próprio (analysis/gerar_complementar.py).
ORDEM_MITIGACAO = [m for m in ORDEM_TODAS if m != "cpu_max_10ms"]

NIVEIS = (0, 2, 4, 8)
NOME_NIVEL = {0: "Zero", 2: "Dois", 4: "Quatro", 8: "Oito"}
NOME_MIT = {"nenhuma": "Nenhuma", "afinidade": "Afinidade", "isolamento": "Isolamento",
            "cpu_max": "Cota", "cpu_weight": "Peso", "prioridade": "Prioridade"}
METRICAS = ["lat_media_ms", "lat_mediana_ms", "lat_p95_ms", "lat_p99_ms", "perdidos_pct",
            "entregues_no_prazo_pct", "fps_efetivo", "espera_ms", "preempcoes",
            "cpu_quadro_ms", "trabalho_ms", "despertar_p99_ms", "carga_cpus",
            "estrangulados_pct"]
NOME_METRICA = {"lat_media_ms": "Media", "lat_mediana_ms": "Mediana", "lat_p95_ms": "Pnovcinco",
                "lat_p99_ms": "Pnovnove", "perdidos_pct": "Perdidos",
                "entregues_no_prazo_pct": "Entrega", "fps_efetivo": "Fps",
                "espera_ms": "Espera", "preempcoes": "Preempcoes", "cpu_quadro_ms": "Cpuquadro",
                "trabalho_ms": "Trabalho", "despertar_p99_ms": "Despertar",
                "carga_cpus": "Cargacpus", "estrangulados_pct": "Estrangulados"}
SLOTS_POR_PERIODO_COTA = 6   # 100 ms de período do cpu.max / 16,67 ms por quadro
JANELA_REGIME_S = 2.0


# ---------------------------------------------------------------------------
# Formatação
# ---------------------------------------------------------------------------
def br(valor, casas: int = 2) -> str:
    if valor is None or (isinstance(valor, float) and not np.isfinite(valor)):
        return "--"
    texto = f"{float(valor):.{casas}f}"
    if texto.startswith("-") and float(texto) == 0:
        texto = texto[1:]
    # \ensuremath: o sinal de menos sai certo no texto e dentro de $...$.
    return texto.replace(".", ",").replace("-", r"\ensuremath{-}")


def br_p(p) -> str:
    """P-valor com vírgula; abaixo de 0,001 vira '<0,001'."""
    if p is None or not np.isfinite(p):
        return "--"
    return r"\ensuremath{<}0,001" if p < 0.001 else br(p, 3)


def rel_p(p) -> str:
    """P-valor com o sinal da relação, para o texto: '= 0,212' ou '< 0,001'."""
    if p is None or not np.isfinite(p):
        return "--"
    return r"\ensuremath{<}~0,001" if p < 0.001 else r"\ensuremath{=}~" + br(p, 3)


def virgula_eixo(x, _pos=None) -> str:
    return f"{x:g}".replace(".", ",")


def escapar(texto: str) -> str:
    trocas = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
              "_": r"\_", "{": r"\{", "}": r"\}"}
    return "".join(trocas.get(c, c) for c in str(texto))


def rotulo_nivel(c: int) -> str:
    return "0 (\\textit{baseline})" if c == 0 else str(c)


# ---------------------------------------------------------------------------
# Análises complementares
# ---------------------------------------------------------------------------
def janelas(quadros: pd.DataFrame, filtro) -> pd.DataFrame:
    """Médias por janela de 2 s de cada execução selecionada."""
    q = quadros[filtro(quadros)].copy()
    if q.empty:
        return pd.DataFrame()
    q["t_s"] = q.groupby(["rodada", "contencao", "mitigacao", "repeticao"])["t_inicio_us"] \
        .transform(lambda s: (s - s.iloc[0]) / 1e6)
    q["janela"] = (q["t_s"] // JANELA_REGIME_S).astype(int)
    g = (q.groupby(["contencao", "mitigacao", "repeticao", "janela"])
         .agg(lat_ms=("latencia_ms", "mean"), espera_ms=("espera_runqueue_us", "mean"),
              n=("latencia_ms", "size"))
         .reset_index())
    g["espera_ms"] /= 1000
    return g[g["n"] >= 20]


def regimes(quadros: pd.DataFrame, trabalho_ms: float) -> tuple[pd.DataFrame, dict]:
    """Classifica janelas pelo número de processos k que dividem a CPU do servidor.

    Sob divisão justa, o servidor recebe 1/(k+1) da CPU e a latência de um
    quadro tende a W·(k+1), em que W é a CPU consumida por quadro; a espera na
    fila tende a W·k. O k de cada janela é estimado pela razão espera/W,
    arredondada. W é a CPU média por quadro das próprias execuções sob
    contenção.
    """
    g = janelas(quadros, lambda q: q["mitigacao"].isin(["nenhuma", "afinidade"])
                & q["contencao"].isin([4, 8]))
    if g.empty:
        return g, {}
    g["k"] = (g["espera_ms"] / trabalho_ms).round().astype(int)
    g["lat_prevista_ms"] = trabalho_ms * (g["k"] + 1)
    res = {}
    for (c, m), sub in g.groupby(["contencao", "mitigacao"]):
        trocas = sub.groupby("repeticao")["k"].nunique()
        res[(c, m)] = {
            "janelas": len(sub),
            "frac_k1": float((sub["k"] == 1).mean()),
            "frac_k2": float((sub["k"] == 2).mean()),
            "reps_com_troca": int((trocas > 1).sum()),
            "reps": int(trocas.size),
            "lat_k1": float(sub.loc[sub["k"] == 1, "lat_ms"].mean()) if (sub["k"] == 1).any()
            else np.nan,
            "lat_k2": float(sub.loc[sub["k"] == 2, "lat_ms"].mean()) if (sub["k"] == 2).any()
            else np.nan,
        }
    return g, res


def fase_cota(quadros: pd.DataFrame) -> pd.DataFrame:
    """Concentração dos prazos perdidos dentro do período de 100 ms do cpu.max.

    100 ms são exatamente 6 períodos de quadro, então a posição de um quadro
    no período da cota é ``seq mod 6`` (a fase entre os dois relógios é fixa
    numa execução). Se as perdas fossem independentes da fase, cada posição
    teria cerca de 1/6 delas.
    """
    linhas = []
    sel = quadros[(quadros["mitigacao"] == "cpu_max") & (quadros["contencao"] > 0)]
    for (c, rep), q in sel.groupby(["contencao", "repeticao"]):
        perdas = q[q["perdeu_prazo"] == 1]
        if len(perdas) < 10:
            linhas.append({"contencao": c, "repeticao": rep, "perdas": len(perdas)})
            continue
        pos = (perdas["seq"] % SLOTS_POR_PERIODO_COTA).value_counts(normalize=True)
        partes = pos.reindex(range(SLOTS_POR_PERIODO_COTA), fill_value=0).sort_values(
            ascending=False).to_numpy()
        linhas.append({"contencao": c, "repeticao": rep, "perdas": len(perdas),
                       "maior_posicao_pct": 100 * partes[0],
                       "duas_maiores_pct": 100 * (partes[0] + partes[1])})
    return pd.DataFrame(linhas)


def resumo_hospedeiro(rodadas: list[Path]) -> dict:
    hosp, vs, porteiro, coleta = [], [], [], []
    for r in rodadas:
        h = r / "hospedeiro"
        if (h / "hospedeiro.csv").exists():
            hosp.append(pd.read_csv(h / "hospedeiro.csv"))
        if (h / "virtsync.csv").exists():
            vs.append(pd.read_csv(h / "virtsync.csv"))
        if (h / "porteiro.csv").exists():
            porteiro.append(pd.read_csv(h / "porteiro.csv"))
        if (h / "coleta.json").exists():
            coleta.append(json.loads((h / "coleta.json").read_text()))
    out: dict = {}
    if hosp:
        d = pd.concat(hosp, ignore_index=True)
        out.update({
            "amostras": len(d),
            "temp_min": d["temp_pkg_c"].min(), "temp_max": d["temp_pkg_c"].max(),
            "temp_media": d["temp_pkg_c"].mean(),
            "freq_media": d["freq_vm_mhz"].mean(),
            "ocup_vm_media": d["ocupacao_vm_pct"].mean(),
            "ocup_irmaos_media": d["ocupacao_irmaos_pct"].mean(),
            "ocup_irmaos_p99": d["ocupacao_irmaos_pct"].quantile(0.99),
            "ocup_ecores_media": d["ocupacao_ecores_pct"].mean(),
        })
    if vs:
        v = pd.concat(vs, ignore_index=True)
        off = pd.to_numeric(v["offset_ns"], errors="coerce") / 1e6
        out.update({"vs_amostras": int(off.notna().sum()), "vs_max_ms": float(off.max()),
                    "vs_mediana_ms": float(off.median())})
    if porteiro:
        p = pd.concat(porteiro, ignore_index=True)
        out.update({"porteiro_tentativas": len(p),
                    "porteiro_p99": float(p["p99_max_ms"].iloc[-1])})
    out["sessao_sinalizada"] = any(c.get("porteiro", {}).get("sessao_sinalizada") for c in coleta)
    return out


# Registros do hospedeiro que ficam fora do git (processos.txt lista os
# processos da máquina; os logs repetem o que os CSVs e o execucao.log já têm).
FORA_DO_GIT = {"processos.txt", "driver.log", "orquestrador.log"}


def duracao_rodada(rodada: Path) -> tuple[str, str, float]:
    linhas = [li for li in (rodada / "execucao.log").read_text(encoding="utf-8").splitlines()
              if li[:4].isdigit()]
    ini = datetime.fromisoformat(linhas[0].split(" ", 1)[0])
    fim = datetime.fromisoformat(linhas[-1].split(" ", 1)[0])
    return ini.strftime("%H:%M de %d/%m/%Y"), fim.strftime("%H:%M de %d/%m/%Y"), \
        (fim - ini).total_seconds() / 60


# ---------------------------------------------------------------------------
# Tabelas
# ---------------------------------------------------------------------------
def com_ic(r, met: str, casas: int = 2) -> str:
    return f"{br(r[met], casas)} [{br(r[met + '_inf'], casas)}; {br(r[met + '_sup'], casas)}]"


ROTULO_CURTO = {"nenhuma": "sem mitigação", "afinidade": "afinidade", "isolamento": "isolamento",
                "cpu_max": "cota", "cpu_weight": "peso", "prioridade": "prioridade"}


def tabela_desempenho(agg: pd.DataFrame, destino: Path) -> None:
    """Desempenho e mecanismo numa tabela só (média das repetições)."""
    li = [
        "% Gerado por analysis/gerar_resultados.py. Não editar à mão.",
        r"\begin{table}[htb]", r"\centering",
        r"\caption{Desempenho e mecanismo por configuração: média das repetições, com o IC de "
        r"95\% por \textit{bootstrap} do p99 entre colchetes. Os prazos perdidos contam só os "
        r"quadros produzidos; a entrega no prazo divide os quadros produzidos no prazo pelo "
        r"total de períodos, incluindo os descartados. Espera na fila, preempções "
        r"involuntárias e CPU consumida são por quadro. Cota: \texttt{cpu.max}; peso: "
        r"\texttt{cpu.weight}; prioridade: \texttt{SCHED\_FIFO} e \textit{nice}. Prazo: "
        r"\PeriodoQuadroMs{}~ms.}",
        r"\label{tab:resultados-desempenho}",
        r"\scriptsize", r"\setlength{\tabcolsep}{3.2pt}",
        r"\begin{tabular}{llrrrrrrr}", r"\toprule",
        r" & & \multicolumn{4}{c}{Desempenho} & \multicolumn{3}{c}{Mecanismo} \\",
        r"\cmidrule(lr){3-6}\cmidrule(lr){7-9}",
        r" & & Média & p99 & Perdidos & Entrega & Espera & Preemp- & CPU \\",
        r"Contenção & Mitigação & (ms) & (ms) & (\%) & (\%) & (ms) & ções & (ms) \\",
        r"\midrule",
    ]
    anterior = None
    for _, r in agg.iterrows():
        c = int(r["contencao"])
        if anterior is not None and c != anterior:
            li.append(r"\addlinespace")
        nivel = rotulo_nivel(c) if c != anterior else ""
        anterior = c
        mit = "--" if c == 0 else ROTULO_CURTO[r["mitigacao"]]
        li.append(f"{nivel} & {mit} & {br(r['lat_media_ms'], 2)} & {com_ic(r, 'lat_p99_ms')} & "
                  f"{br(r['perdidos_pct'], 1)} & {br(r['entregues_no_prazo_pct'], 1)} & "
                  f"{br(r['espera_ms'], 2)} & {br(r['preempcoes'], 2)} & "
                  f"{br(r['cpu_quadro_ms'], 2)} \\\\")
    li += [r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    destino.write_text("\n".join(li) + "\n", encoding="utf-8")


def tabela_testes(testes: pd.DataFrame, rec: pd.DataFrame, destino: Path) -> None:
    li = [
        "% Gerado por analysis/gerar_resultados.py. Não editar à mão.",
        r"\begin{table}[htb]", r"\centering",
        r"\caption{Cada mitigação contra a mesma contenção sem mitigação. $\delta$: delta de "
        r"Cliff (negativo quando a mitigação reduz o p99); $p_{H}$: p-valor do Mann--Whitney "
        r"corrigido por Holm na família de 15 comparações. Recuperação: fração da perda em "
        r"relação ao \textit{baseline} que a mitigação devolve (1 = volta ao "
        r"\textit{baseline}; 0 = não muda), com IC de 95\%. O nível 2, sem perda a "
        r"recuperar e sem nenhuma diferença significativa, foi omitido.}",
        r"\label{tab:resultados-testes}",
        r"\scriptsize", r"\setlength{\tabcolsep}{4pt}",
        r"\begin{tabular}{llrrrr}", r"\toprule",
        r" & & \multicolumn{3}{c}{p99 da latência} & Entrega no prazo \\",
        r"\cmidrule(lr){3-5}\cmidrule(lr){6-6}",
        r"Contenção & Mitigação & $\delta$ & $p_{H}$ & Recuperação & Recuperação \\",
        r"\midrule",
    ]
    t = testes[(testes["familia"] == "RQ2")]
    for c in (4, 8):
        if c == 8:
            li.append(r"\addlinespace")
        for i, m in enumerate(inf.MITIGACOES):
            tp = t[(t["metrica"] == "lat_p99_ms") & (t["contencao_a"] == c)
                   & (t["mitigacao_a"] == m)]
            rp = rec[(rec["contencao"] == c) & (rec["mitigacao"] == m)
                     & (rec["metrica"] == "lat_p99_ms")]
            re_ = rec[(rec["contencao"] == c) & (rec["mitigacao"] == m)
                      & (rec["metrica"] == "entregues_no_prazo_pct")]
            if tp.empty:
                continue
            tp, rp, re_ = tp.iloc[0], rp.iloc[0], re_.iloc[0]
            li.append(
                f"{c if i == 0 else ''} & {escapar(estilo.rotulo(m))} & "
                f"{br(tp['delta_cliff'], 2)} & {br_p(tp['p_holm'])} & "
                f"{br(rp['recuperacao'], 2)} [{br(rp['recuperacao_inf'], 2)}; "
                f"{br(rp['recuperacao_sup'], 2)}] & "
                f"{br(re_['recuperacao'], 2)} [{br(re_['recuperacao_inf'], 2)}; "
                f"{br(re_['recuperacao_sup'], 2)}] \\\\")
    li += [r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    destino.write_text("\n".join(li) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Figuras
# ---------------------------------------------------------------------------
def _salvar(fig, nome: str, artigo: Path) -> None:
    (artigo / "figuras").mkdir(parents=True, exist_ok=True)
    (RAIZ / "analysis" / "figuras").mkdir(parents=True, exist_ok=True)
    # Sem data de criação no PDF: a mesma análise gera o mesmo arquivo, byte a byte.
    fig.savefig(artigo / "figuras" / f"{nome}.pdf", format="pdf",
                metadata={"CreationDate": None})
    fig.savefig(RAIZ / "analysis" / "figuras" / f"{nome}.png", format="png")
    plt.close(fig)


def figura_p99(agg: pd.DataFrame, prazo: float, artigo: Path) -> None:
    estilo.aplicar()
    fig, eixos = plt.subplots(1, 2, figsize=(6.6, 3.0))
    deslocs = {m: (i - 2.5) * 0.12 for i, m in enumerate(ORDEM_MITIGACAO)}
    for ax, (met, titulo, eixo) in zip(eixos, (
            ("lat_p99_ms", "(a) p99 da latência de quadro", "p99 (ms)"),
            ("entregues_no_prazo_pct", "(b) Entrega no prazo", "Períodos com quadro no prazo (%)")
    ), strict=True):
        for m in ORDEM_MITIGACAO:
            sub = agg[(agg["mitigacao"] == m)]
            if m != "nenhuma":
                sub = sub[sub["contencao"] > 0]
            x = np.array([NIVEIS.index(c) + (0 if c == 0 else deslocs[m])
                          for c in sub["contencao"]])
            y = sub[met].to_numpy()
            err = np.vstack([y - sub[met + "_inf"].to_numpy(), sub[met + "_sup"].to_numpy() - y])
            ax.errorbar(x, y, yerr=err, fmt=estilo.marcador_de(m), color=estilo.cor_de(m),
                        markersize=4, elinewidth=1, capsize=2, label=estilo.rotulo(m),
                        linestyle="none")
        if met == "lat_p99_ms":
            ax.axhline(prazo, color=estilo.TINTA_TENUE, linestyle=":", linewidth=1)
            ax.text(-0.45, prazo + 0.4, f"prazo de {br(prazo, 1)} ms", fontsize=7,
                    color=estilo.TINTA_SECUNDARIA)
        ax.set_xticks(range(len(NIVEIS)), [str(c) for c in NIVEIS])
        ax.set_xlabel("Processos concorrentes")
        ax.set_ylabel(eixo)
        ax.yaxis.set_major_formatter(FuncFormatter(virgula_eixo))
        ax.set_title(titulo, loc="left", fontsize=9, color=estilo.TINTA_PRIMARIA)
    h, lab = eixos[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="lower center", ncol=3, fontsize=7, bbox_to_anchor=(0.5, -0.13))
    fig.tight_layout()
    _salvar(fig, "resultados-p99", artigo)


def figura_ecdf(quadros: pd.DataFrame, prazo: float, artigo: Path) -> None:
    estilo.aplicar()
    fig, eixos = plt.subplots(1, 2, figsize=(6.4, 3.2), sharey=True)
    pontos = np.linspace(0, 100, 801)

    def curva(v):
        return np.percentile(v, pontos)

    base = quadros.loc[quadros["contencao"] == 0, "latencia_ms"].to_numpy()
    for ax, nivel, letra in zip(eixos, (4, 8), "ab", strict=True):
        ax.plot(curva(base), pontos, color=estilo.CINZA_CONTEXTO, linewidth=3.2,
                label="baseline, sem carga", zorder=1)
        for m in ORDEM_MITIGACAO:
            v = quadros.loc[(quadros["contencao"] == nivel) & (quadros["mitigacao"] == m),
                            "latencia_ms"].to_numpy()
            if v.size:
                ax.plot(curva(v), pontos, color=estilo.cor_de(m), linestyle=estilo.traco_de(m),
                        linewidth=1.5, label=estilo.rotulo(m), zorder=2)
        ax.axvline(prazo, color=estilo.TINTA_TENUE, linestyle=":", linewidth=1)
        ax.text(prazo - 0.4, 50, f"prazo de {br(prazo, 1)} ms", fontsize=7, rotation=90,
                ha="right", va="center", color=estilo.TINTA_SECUNDARIA)
        ax.set_xlim(8, 36)
        ax.set_ylim(0, 101)
        ax.xaxis.set_major_formatter(FuncFormatter(virgula_eixo))
        ax.set_title(f"({letra}) {nivel} processos concorrentes", loc="left", fontsize=9,
                     color=estilo.TINTA_PRIMARIA)
        ax.set_xlabel("Latência de quadro (ms)")
    eixos[0].set_ylabel("Quadros acumulados (%)")
    h, lab = eixos[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="lower center", ncol=4, fontsize=7, bbox_to_anchor=(0.5, -0.09),
               handlelength=2.6)
    fig.tight_layout()
    _salvar(fig, "resultados-ecdf", artigo)


def figura_mecanismo(ok: pd.DataFrame, jan: pd.DataFrame, trabalho: float, artigo: Path) -> None:
    estilo.aplicar()
    fig, eixos = plt.subplots(1, 2, figsize=(6.6, 3.0))
    ax = eixos[0]
    for m in ORDEM_MITIGACAO:
        sub = ok[ok["mitigacao"] == m]
        ax.scatter(sub["espera_ms"], sub["lat_media_ms"], s=14, marker=estilo.marcador_de(m),
                   color=estilo.cor_de(m), label=estilo.rotulo(m), alpha=0.85, linewidths=0)
    xs = np.linspace(0, max(ok["espera_ms"].max(), 1) * 1.05, 10)
    ax.plot(xs, xs + trabalho, color=estilo.TINTA_TENUE, linestyle="--", linewidth=1)
    ax.text(xs[-1], xs[-1] + trabalho, "CPU por quadro + espera ", fontsize=7, ha="right",
            va="bottom", color=estilo.TINTA_SECUNDARIA)
    ax.set_xlabel("Espera na fila (ms por quadro)")
    ax.set_ylabel("Latência média (ms)")
    ax.set_title("(a) Cada execução", loc="left", fontsize=9, color=estilo.TINTA_PRIMARIA)
    ax = eixos[1]
    if not jan.empty:
        for (c, m), sub in jan.groupby(["contencao", "mitigacao"]):
            ax.scatter(sub["espera_ms"] / trabalho, sub["lat_ms"], s=8,
                       marker="o" if c == 4 else "s", color=estilo.cor_de(m), alpha=0.5,
                       linewidths=0, label=f"{c} processos, {estilo.rotulo(m)}")
        ks = np.array([0, 1, 2, 3])
        ax.plot(ks, trabalho * (ks + 1), color=estilo.TINTA_TENUE, linestyle="--", linewidth=1)
        ax.text(2.9, trabalho * 3.95, "W·(k+1)", fontsize=7, ha="right",
                color=estilo.TINTA_SECUNDARIA)
    ax.set_xlabel("Espera / CPU por quadro (k estimado)")
    ax.set_ylabel("Latência média na janela de 2 s (ms)")
    ax.set_title("(b) Janelas sem mitigação e com afinidade", loc="left", fontsize=9,
                 color=estilo.TINTA_PRIMARIA)
    for a in eixos:
        a.xaxis.set_major_formatter(FuncFormatter(virgula_eixo))
        a.yaxis.set_major_formatter(FuncFormatter(virgula_eixo))
    h, lab = eixos[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="lower center", ncol=3, fontsize=7, bbox_to_anchor=(0.5, -0.13))
    eixos[1].legend(fontsize=6, loc="upper left")
    fig.tight_layout()
    _salvar(fig, "resultados-mecanismo", artigo)


# ---------------------------------------------------------------------------
# Macros
# ---------------------------------------------------------------------------
DIGITOS = {"0": "Zero", "1": "Um", "2": "Dois", "3": "Tres", "4": "Quatro", "5": "Cinco",
           "6": "Seis", "7": "Sete", "8": "Oito", "9": "Nove"}


def nome_macro(k: str) -> str:
    """Nome de comando LaTeX válido: só letras."""
    k = "".join(DIGITOS.get(ch, ch) for ch in k)
    return "".join(ch for ch in k if ch.isascii() and ch.isalpha())


def macros(m: dict[str, str], destino: Path) -> None:
    li = ["% Gerado por analysis/gerar_resultados.py. Não editar à mão."]
    vistos = set()
    for k, v in m.items():
        nome = nome_macro(k)
        assert nome not in vistos, f"macro repetida: {nome}"
        vistos.add(nome)
        li.append(f"\\newcommand{{\\{nome}}}{{{v}}}")
    destino.write_text("\n".join(li) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rodadas", nargs="+")
    ap.add_argument("--artigo", type=Path, default=RAIZ / "article")
    ap.add_argument("--processados", type=Path, default=None)
    ap.add_argument("--aceite", type=Path, default=None,
                    help="rodada dos testes de aceite (com aceite.txt de conferir_aceite.py)")
    ap.add_argument("--validacao", type=Path, default=None,
                    help="diretório da validação do convidado (validacao.json)")
    ap.add_argument("--escalonador", type=Path, default=None,
                    help="escalonador.txt com base_slice_ns lido no convidado")
    args = ap.parse_args()

    rodadas = []
    for r in args.rodadas:
        p = Path(r)
        rodadas.append(p if p.is_dir() else RAIZ / "data" / "raw" / r)
    nome = rodadas[0].name
    proc = args.processados or RAIZ / "data" / "processed" / nome
    proc.mkdir(parents=True, exist_ok=True)
    (args.artigo / "tabelas").mkdir(parents=True, exist_ok=True)

    por_exec, quadros = carregar_execucoes(rodadas)
    por_exec = marcar_sentinela(por_exec)
    por_exec.to_csv(proc / "por-execucao.csv", index=False)
    ok = por_exec[por_exec["estado"] == "ok"].copy()
    chaves_ok = ok[["rodada", "contencao", "mitigacao", "repeticao"]]
    quadros = quadros.merge(chaves_ok, on=list(chaves_ok.columns))
    prazo = float(ok["periodo_ms"].iloc[0])

    agg = inf.agregar(ok, METRICAS)
    agg["ordem"] = agg["mitigacao"].map(ORDEM_MITIGACAO.index)
    agg = agg.sort_values(["contencao", "ordem"]).reset_index(drop=True)
    agg.to_csv(proc / "por-configuracao.csv", index=False)

    testes = inf.familias(ok)
    testes.to_csv(proc / "testes.csv", index=False)
    sinalizadas = ok[ok["sinalizada"]]
    if len(sinalizadas):
        sens = inf.familias(ok[~ok["sinalizada"]])
        sens.to_csv(proc / "testes-sem-sinalizadas.csv", index=False)
    else:
        sens = None

    h1 = pd.DataFrame([inf.razao_h1(ok, c) for c in (2, 4, 8)])
    h1.to_csv(proc / "h1.csv", index=False)
    h2 = inf.avaliar_h2(testes)
    h2.to_csv(proc / "h2.csv", index=False)
    rec = pd.DataFrame([{"contencao": c, "mitigacao": m, "metrica": met,
                         **inf.recuperacao(ok, c, m, met)}
                        for c in (4, 8) for m in inf.MITIGACOES
                        for met in ("lat_p99_ms", "entregues_no_prazo_pct")])
    rec.to_csv(proc / "recuperacao.csv", index=False)

    trabalho = float(ok.loc[(ok["contencao"].isin([4, 8]))
                            & (ok["mitigacao"].isin(["nenhuma", "afinidade"])),
                            "cpu_quadro_ms"].mean())
    jan, reg = regimes(quadros, trabalho)
    jan.to_csv(proc / "janelas-regimes.csv", index=False)
    fase = fase_cota(quadros)
    fase.to_csv(proc / "fase-cota.csv", index=False)
    hosp = resumo_hospedeiro(rodadas)

    tabela_desempenho(agg, args.artigo / "tabelas" / "resultados-desempenho.tex")
    tabela_testes(testes, rec, args.artigo / "tabelas" / "resultados-testes.tex")
    figura_p99(agg, prazo, args.artigo)
    figura_ecdf(quadros, prazo, args.artigo)
    figura_mecanismo(ok, jan, trabalho, args.artigo)

    # ------------------------------------------------------------- macros ---
    m: dict[str, str] = {}
    resumo = pd.concat([pd.read_csv(r / "resumo.csv") for r in rodadas], ignore_index=True)
    m["ResRodada"] = escapar(nome)
    m["ResRodadas"] = str(len(rodadas))
    m["ResExecucoes"] = str(len(por_exec))
    m["ResExecucoesOk"] = str(len(ok))
    m["ResFalhas"] = str(int((por_exec["estado"] != "ok").sum()))
    m["ResNovasTentativas"] = str(int(len(resumo) - len(resumo.drop_duplicates(
        ["config_id", "repeticao"]))))
    reps = ok.groupby(["contencao", "mitigacao"]).size()
    m["ResRepMin"], m["ResRepMax"] = str(int(reps.min())), str(int(reps.max()))
    ini, fim, dur = duracao_rodada(rodadas[0])
    m["ResInicio"], m["ResFim"] = ini, fim
    m["ResDuracaoMin"] = br(dur, 0)
    m["ResDuracaoH"] = br(dur / 60, 1)
    # Só o que está no git: um clone novo precisa chegar ao mesmo número.
    m["ResTamanhoMiB"] = br(sum(p.stat().st_size for r in rodadas for p in r.rglob("*")
                                if p.is_file() and p.name not in FORA_DO_GIT) / 2**20, 1)
    m["ResIterRender"] = str(int(ok["iter_render"].iloc[0]))
    m["ResIterEncode"] = str(int(ok["iter_encode"].iloc[0]))
    m["ResTrabalhoBase"] = br(float(ok.loc[ok["contencao"] == 0, "trabalho_ms"].mean()), 2)
    m["ResCpuQuadroContencao"] = br(trabalho, 2)
    m["ResCpuQuadroMin"] = br(ok["cpu_quadro_ms"].min(), 2)
    m["ResCpuQuadroMax"] = br(ok["cpu_quadro_ms"].max(), 2)
    m["ResCpuQuadroRef"] = br(float(ok["cpu_quadro_ref_ms"].iloc[0]), 2)
    m["ResSinalizadas"] = str(len(sinalizadas))
    m["ResSinalDespertar"] = str(int(ok["sinal_despertar"].fillna(False).sum()))
    m["ResSinalCpu"] = str(int(ok["sinal_cpu"].fillna(False).sum()))
    m["ResLimiteDespertar"] = br(LIMITE_DESPERTAR_P99_MS, 0)
    m["ResToleranciaCpu"] = br(100 * TOLERANCIA_CPU_QUADRO, 0)
    m["ResDespertarMax"] = br(ok["despertar_p99_ms"].max(), 2)
    m["ResDespertarMediana"] = br(ok["despertar_p99_ms"].median(), 2)
    m["ResDespertarAvaliadas"] = str(int(ok["despertar_p99_ms"].notna().sum()))

    for (c, mit), r in agg.set_index(["contencao", "mitigacao"]).iterrows():
        pref = f"Res{NOME_NIVEL[c]}{NOME_MIT[mit]}"
        for met, nm in NOME_METRICA.items():
            if met not in r or not np.isfinite(r[met]):
                continue
            casas = 1 if met in ("perdidos_pct", "entregues_no_prazo_pct",
                                 "estrangulados_pct", "fps_efetivo") else 2
            m[pref + nm] = br(r[met], casas)
            if met in ("lat_media_ms", "lat_p99_ms", "entregues_no_prazo_pct", "espera_ms"):
                m[pref + nm + "Inf"] = br(r[met + "_inf"], casas)
                m[pref + nm + "Sup"] = br(r[met + "_sup"], casas)
        sub = ok[(ok["contencao"] == c) & (ok["mitigacao"] == mit)]
        m[pref + "PnovnoveMin"] = br(sub["lat_p99_ms"].min(), 2)
        m[pref + "PnovnoveMax"] = br(sub["lat_p99_ms"].max(), 2)
        m[pref + "PerdidosMax"] = br(sub["perdidos_pct"].max(), 2)
        m[pref + "MediaRepMin"] = br(sub["lat_media_ms"].min(), 2)
        m[pref + "MediaRepMax"] = br(sub["lat_media_ms"].max(), 2)
        m[pref + "Reps"] = str(len(sub))

    base = ok[ok["contencao"] == 0]
    m["ResBaseCVPnovnove"] = br(100 * base["lat_p99_ms"].std(ddof=1) / base["lat_p99_ms"].mean(), 1)

    for _, r in h1.iterrows():
        if "razao" not in r or not np.isfinite(r.get("razao", np.nan)):
            continue
        p = f"ResHUm{NOME_NIVEL[int(r['contencao'])]}"
        m[p + "DegPnovnove"] = br(r["deg_p99_pct"], 1)
        m[p + "DegMedia"] = br(r["deg_media_pct"], 1)
        m[p + "Razao"] = br(r["razao"], 3)
        m[p + "RazaoInf"] = br(r["razao_inf"], 3)
        m[p + "RazaoSup"] = br(r["razao_sup"], 3)
    h1_4_8 = h1[h1["contencao"].isin([4, 8])]
    m["ResHUmSustentada"] = "sim" if (h1_4_8["razao_inf"] > 1).all() else "não"

    for _, r in h2.iterrows():
        p = f"ResHDois{NOME_NIVEL[int(r['contencao'])]}"
        m[p + "Delta"] = br(r["delta_cliff"], 2)
        m[p + "Sustentada"] = "sim" if r["sustentada"] else "não"
    m["ResHDoisSustentada"] = "sim" if h2["sustentada"].all() else "não"
    for _, r in testes[testes["familia"] == "H2"].iterrows():
        p = f"ResHDois{NOME_NIVEL[int(r['contencao_a'])]}{NOME_METRICA.get(r['metrica'], 'X')}"
        m[p + "P"] = br_p(r.get("p_holm", np.nan))
        m[p + "PRel"] = rel_p(r.get("p_holm", np.nan))
        m[p + "DeltaCliff"] = br(r.get("delta_cliff", np.nan), 2)

    for _, r in testes[testes["familia"] == "RQ1"].iterrows():
        p = f"ResRQUm{NOME_NIVEL[int(r['contencao_a'])]}{NOME_METRICA[r['metrica']]}"
        m[p + "P"] = br_p(r.get("p_holm", np.nan))
        m[p + "PRel"] = rel_p(r.get("p_holm", np.nan))
        m[p + "Delta"] = br(r.get("delta_cliff", np.nan), 2)

    rq2 = testes[testes["familia"] == "RQ2"]
    for met in ("lat_p99_ms", "entregues_no_prazo_pct"):
        sub = rq2[rq2["metrica"] == met]
        m[f"ResRQDois{NOME_METRICA[met]}Significativas"] = str(int(sub["significativo"].sum()))
        m[f"ResRQDois{NOME_METRICA[met]}PMax"] = br_p(sub["p_holm"].max())
    for _, r in rec.iterrows():
        if not np.isfinite(r.get("recuperacao", np.nan)):
            continue
        p = (f"ResRec{NOME_NIVEL[int(r['contencao'])]}{NOME_MIT[r['mitigacao']]}"
             f"{NOME_METRICA[r['metrica']]}")
        m[p] = br(r["recuperacao"], 2)
        m[p + "Inf"] = br(r["recuperacao_inf"], 2)
        m[p + "Sup"] = br(r["recuperacao_sup"], 2)

    if sens is not None:
        mudou = (testes.set_index(["familia", "metrica", "contencao_a", "mitigacao_a"])
                 ["significativo"] != sens.set_index(["familia", "metrica", "contencao_a",
                                                      "mitigacao_a"])["significativo"])
        m["ResSensMudancas"] = str(int(mudou.sum()))
    else:
        m["ResSensMudancas"] = "0"

    for (c, mit), r in reg.items():
        p = f"ResReg{NOME_NIVEL[c]}{NOME_MIT[mit]}"
        m[p + "FracKUm"] = br(100 * r["frac_k1"], 0)
        m[p + "FracKDois"] = br(100 * r["frac_k2"], 0)
        m[p + "RepsTroca"] = str(r["reps_com_troca"])
        m[p + "LatKUm"] = br(r["lat_k1"], 1)
        m[p + "LatKDois"] = br(r["lat_k2"], 1)
    m["ResPrevKUm"] = br(2 * trabalho, 1)
    m["ResPrevKDois"] = br(3 * trabalho, 1)

    # Espera de cada quadro: p99 por repetição (média entre repetições) e fração
    # de quadros que esperaram mais de 0,1 ms na fila.
    for (c, mit), sub in quadros.groupby(["contencao", "mitigacao"]):
        if c not in (4, 8) or mit not in ("cpu_weight", "prioridade", "isolamento"):
            continue
        esp = sub["espera_runqueue_us"] / 1000.0
        p99 = esp.groupby(sub["repeticao"]).quantile(0.99).mean()
        p = f"Res{NOME_NIVEL[c]}{NOME_MIT[mit]}EsperaQuadro"
        m[p + "Pnovnove"] = br(p99, 2)
        m[p + "Max"] = br(esp.max(), 2)
        m[p + "Frac"] = br(100 * (esp > 0.1).mean(), 1)

    # CPU por quadro quando a CPU do servidor fica ociosa entre quadros
    # (baseline e isolamento) contra quando a carga a mantém ocupada.
    ocioso = ok[(ok["contencao"] == 0) | (ok["mitigacao"] == "isolamento")]["cpu_quadro_ms"]
    m["ResCpuQuadroOcioso"] = br(float(ocioso.mean()), 2)
    m["ResCpuQuadroReducao"] = br(100 * (1 - trabalho / float(ocioso.mean())), 1)

    for c in (2, 4, 8):
        sub = fase[(fase["contencao"] == c)] if not fase.empty else pd.DataFrame()
        if not sub.empty and "maior_posicao_pct" in sub:
            p = f"ResFase{NOME_NIVEL[c]}"
            m[p + "Maior"] = br(sub["maior_posicao_pct"].mean(), 0)
            m[p + "DuasMaiores"] = br(sub["duas_maiores_pct"].mean(), 0)
            m[p + "Reps"] = str(int(sub["maior_posicao_pct"].notna().sum()))
    m["ResFaseUniforme"] = br(100 / SLOTS_POR_PERIODO_COTA, 1)

    for k, v in hosp.items():
        if isinstance(v, bool):
            m["ResHosp" + k.title().replace("_", "")] = "sim" if v else "não"
        elif isinstance(v, (int, np.integer)):
            m["ResHosp" + k.title().replace("_", "")] = str(int(v))
        elif v is not None and np.isfinite(v):
            m["ResHosp" + k.title().replace("_", "")] = br(v, 1 if "temp" in k or "ocup" in k
                                                             else 2)
    if args.aceite:
        linhas = (args.aceite / "aceite.txt").read_text(encoding="utf-8").splitlines()
        m["ResAceiteCriterios"] = str(sum(li.startswith("[") for li in linhas))
        m["ResAceiteAprovados"] = str(sum(li.startswith("[PASSOU]") for li in linhas))
        m["ResAceiteExecucoes"] = str(len(pd.read_csv(args.aceite / "resumo.csv")))
    if args.validacao:
        val = json.loads((args.validacao / "validacao.json").read_text(encoding="utf-8"))
        m["ResValCriticos"] = str(val["resumo"]["criticos"])
        m["ResValCriticosOk"] = str(val["resumo"]["criticos_ok"])
    if args.escalonador:
        campos = dict(li.split("=", 1) for li in
                      args.escalonador.read_text(encoding="utf-8").splitlines()
                      if "=" in li and not li.startswith("#"))
        m["ResFatiaBaseMs"] = br(int(campos["base_slice_ns"]) / 1e6, 1)
    macros(m, args.artigo / "tabelas" / "resultados-macros.tex")
    (proc / "macros.json").write_text(json.dumps(m, ensure_ascii=False, indent=1),
                                      encoding="utf-8")
    print(f"execucoes: {len(por_exec)} ({len(ok)} ok) | sinalizadas: {len(sinalizadas)}")
    print(f"macros: {len(m)} | saidas em {args.artigo} e {proc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
