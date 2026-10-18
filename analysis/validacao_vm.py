#!/usr/bin/env python3
"""Figuras, tabelas e relatório da validação da máquina virtual.

Uso:
    validacao_vm.py [DIR_RODADA] [--saida DIR] [--sem-copia]

Sem argumento, usa a rodada mais recente em ``data/validacao-vm/``. A rodada
é o que ``scripts/vm/validar_vm.sh`` produz: o resultado dos mecanismos do
convidado (``validacao/``) e o baseline do servidor sob três condições do
hospedeiro (``ameacas/``).

A pergunta aqui não é sobre mitigação, e sim sobre o instrumento: a VM mede
o que o experimento quer medir? Para isso interessam a estabilidade do
baseline entre repetições, o tamanho do efeito do hospedeiro ocupado e se o
convidado consegue enxergar esse efeito (tempo roubado, pressão de CPU).

A latência de quadro é período menos folga: do instante em que o quadro é
liberado até o fim da codificação e do envio, a métrica principal definida
no 2º Entregável. A repetição é a unidade de análise; os quadros de uma
mesma execução são resumidos antes de qualquer comparação.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "analysis" / "src"))

from analise import estatistica as est  # noqa: E402
from analise import estilo  # noqa: E402
from analise.carregar import ler_csv_com_cabecalho  # noqa: E402

MS = 1000.0
CONDICOES = ["ocioso", "fora-da-vm", "todas"]
ROTULO_CONDICAO = {
    "ocioso": "hospedeiro ocioso",
    "fora-da-vm": "hospedeiro ocupado fora da VM",
    "todas": "hospedeiro ocupado em todas as CPUs",
}
# Nome curto para eixos e tabelas, sem quebrar a linha.
ROTULO_CURTO = {"ocioso": "ocioso", "fora-da-vm": "ocupado fora da VM", "todas": "ocupado em todas"}


def cor_condicao(c: str) -> str:
    return estilo.CORES[CONDICOES.index(c)]


def _br(valor: float, casas: int = 2) -> str:
    """Número com vírgula decimal, como o artigo em português exige."""
    if valor is None or (isinstance(valor, float) and np.isnan(valor)):
        return "--"
    return f"{valor:.{casas}f}".replace(".", ",")


def _escapar(texto: str) -> str:
    trocas = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
              "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
              "^": r"\textasciicircum{}"}
    return "".join(trocas.get(c, c) for c in str(texto))


# ---------------------------------------------------------------------------
# Leitura
# ---------------------------------------------------------------------------
def resolver_rodada(alvo: str | None) -> Path:
    base = RAIZ / "data" / "validacao-vm"
    if alvo:
        caminho = Path(alvo)
        if not caminho.is_dir():
            caminho = base / alvo
        if not caminho.is_dir():
            raise SystemExit(f"rodada não encontrada: {alvo}")
        return caminho
    rodadas = sorted(d for d in base.glob("*") if (d / "ameacas").is_dir())
    if not rodadas:
        raise SystemExit(f"nenhuma rodada em {base}")
    return rodadas[-1]


def carregar(dir_rodada: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Devolve (quadros, execucoes): uma linha por quadro e uma por repetição."""
    quadros, execucoes = [], []
    for arq in sorted((dir_rodada / "ameacas").glob("*/rep*/quadros.csv")):
        meta_exec = json.loads((arq.parent / "execucao.json").read_text(encoding="utf-8"))
        df, meta = ler_csv_com_cabecalho(arq)
        df = df[df["aquecimento"] == 0].copy()
        periodo = float(meta["periodo_us"])
        df["latencia_us"] = periodo - df["folga_us"]
        df["condicao"] = meta_exec["condicao"]
        df["repeticao"] = int(meta_exec["repeticao"])
        quadros.append(df)

        conv = meta_exec["convidado"]
        janela_us = (meta_exec["duracao_s"] + meta_exec["aquecimento_s"]) * 1e6
        execucoes.append({
            "condicao": meta_exec["condicao"],
            "repeticao": int(meta_exec["repeticao"]),
            "periodo_us": periodo,
            "iteracoes_render": int(meta["iteracoes_render"]),
            "iteracoes_encode": int(meta["iteracoes_encode"]),
            "steal_pct": float(conv["steal_pct"]),
            # PSI "some" acumula o tempo em que ao menos uma tarefa esperou CPU.
            "psi_cpu_pct": 100.0 * conv["psi_cpu_some_us"] / janela_us,
        })
    if not quadros:
        raise SystemExit(f"sem quadros em {dir_rodada / 'ameacas'}")
    return pd.concat(quadros, ignore_index=True), pd.DataFrame(execucoes)


def resumir(quadros: pd.DataFrame, execucoes: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por repetição com os descritores da latência e do mecanismo."""
    linhas = []
    for (cond, rep), g in quadros.groupby(["condicao", "repeticao"]):
        lat = est.resumir_serie(g["latencia_us"] / MS)
        linhas.append({
            "condicao": cond, "repeticao": rep, "quadros": lat["n"],
            "lat_media_ms": lat["media"], "lat_p50_ms": lat["p50"],
            "lat_p95_ms": lat["p95"], "lat_p99_ms": lat["p99"], "lat_max_ms": lat["maximo"],
            "prazos_perdidos_pct": 100.0 * g["perdeu_prazo"].mean(),
            "espera_fila_ms": g["espera_runqueue_us"].mean() / MS,
            "cpu_por_quadro_ms": g["exec_cpu_us"].mean() / MS,
            "preempcoes_por_quadro": g["ctx_involuntario"].mean(),
        })
    por_rep = pd.DataFrame(linhas).merge(execucoes, on=["condicao", "repeticao"])
    por_rep["ordem_condicao"] = por_rep["condicao"].map(CONDICOES.index)
    return por_rep.sort_values(["ordem_condicao", "repeticao"]).drop(columns="ordem_condicao")


def agregar(por_rep: pd.DataFrame) -> pd.DataFrame:
    linhas = []
    for cond in CONDICOES:
        g = por_rep[por_rep["condicao"] == cond]
        if g.empty:
            continue
        p99, p99_lo, p99_hi = est.ic_bootstrap(g["lat_p99_ms"])
        linhas.append({
            "condicao": cond, "repeticoes": len(g),
            "lat_media_ms": g["lat_media_ms"].mean(),
            "lat_p99_ms": p99, "lat_p99_ic_inf": p99_lo, "lat_p99_ic_sup": p99_hi,
            "lat_p99_cv_pct": 100 * g["lat_p99_ms"].std(ddof=1) / g["lat_p99_ms"].mean()
            if len(g) > 1 else np.nan,
            "prazos_perdidos_pct": g["prazos_perdidos_pct"].mean(),
            "espera_fila_ms": g["espera_fila_ms"].mean(),
            "cpu_por_quadro_ms": g["cpu_por_quadro_ms"].mean(),
            "steal_pct": g["steal_pct"].mean(), "steal_max_pct": g["steal_pct"].max(),
            "psi_cpu_pct": g["psi_cpu_pct"].mean(),
            "iteracoes_render_min": int(g["iteracoes_render"].min()),
            "iteracoes_render_max": int(g["iteracoes_render"].max()),
        })
    return pd.DataFrame(linhas)


# ---------------------------------------------------------------------------
# Figuras
# ---------------------------------------------------------------------------
def figura_distribuicao(quadros: pd.DataFrame, destino: Path) -> list[Path]:
    """ECDF e cauda (CCDF) da latência, uma curva fina por repetição.

    Uma curva por repetição, e não uma por condição com todos os quadros
    somados, porque a pergunta é justamente se as repetições concordam: um
    baseline estável aparece como um feixe estreito de curvas.
    """
    estilo.aplicar()
    fig, (ax_e, ax_c) = plt.subplots(1, 2, figsize=(6.3, 3.0), sharex=True)
    periodo_ms = float(1e3 / 60)
    for cond in CONDICOES:
        g = quadros[quadros["condicao"] == cond]
        for i, (_, rep) in enumerate(g.groupby("repeticao")):
            v = np.sort(rep["latencia_us"].to_numpy(dtype=float)) / MS
            f = np.arange(1, v.size + 1) / v.size
            kw = dict(color=cor_condicao(cond), linestyle=estilo.TRACOS[CONDICOES.index(cond)],
                      linewidth=1.1, alpha=0.8, label=ROTULO_CONDICAO[cond] if i == 0 else None)
            ax_e.plot(v, f, **kw)
            ax_c.plot(v, 1 - f + 1 / v.size, **kw)
    # Eixo x em escala log: sob o hospedeiro ocupado a latência vai de
    # milissegundos a segundos, e a escala linear esmagaria o baseline no zero.
    ticks = [t for t in (5, 10, 20, 50, 100, 1000, 5000)
             if t <= max(20.0, quadros["latencia_us"].max() / MS * 1.5)]
    for ax in (ax_e, ax_c):
        ax.set_xscale("log")
        ax.set_xticks(ticks)
        ax.set_xticklabels([str(t) for t in ticks])
        ax.minorticks_off()
        ax.axvline(periodo_ms, color=estilo.TINTA_TENUE, linewidth=1, linestyle=(0, (2, 2)))
    ax_e.annotate(f"prazo\n{_br(periodo_ms, 1)} ms", xy=(periodo_ms, 0.30), xytext=(4, 0),
                  textcoords="offset points", ha="left", fontsize=7, color=estilo.TINTA_TENUE)
    ax_e.set_ylim(0, 1.02)
    ax_e.set_yticks([0, 0.5, 0.95, 1.0])
    ax_e.set_yticklabels(["0", "50", "95", "100"])
    ax_c.set_yscale("log")
    ax_c.set_ylim(1e-4, 1.2)
    ax_c.set_yticks([1, 0.1, 0.01, 0.001, 0.0001])
    ax_c.set_yticklabels(["100", "10", "1", "0,1", "0,01"])
    estilo.finalizar(ax_e, "(a) Distribuição acumulada", "Latência de quadro (ms)",
                     "Quadros com latência até x (%)", legenda=False)
    estilo.finalizar(ax_c, "(b) Cauda, em escala log", "Latência de quadro (ms)",
                     "Quadros com latência acima de x (%)", legenda=False)
    ax_c.minorticks_off()
    alcas, nomes = ax_e.get_legend_handles_labels()
    fig.legend(alcas, nomes, loc="lower center", ncol=3, bbox_to_anchor=(0.5, 0.0),
               title="Condição do hospedeiro (uma curva por repetição)")
    fig.tight_layout(rect=(0, 0.16, 1, 1))
    return estilo.salvar(fig, destino)


def figura_p99(por_rep: pd.DataFrame, agregado: pd.DataFrame, destino: Path) -> list[Path]:
    """p99 de cada repetição, com a média e o IC de 95% por bootstrap."""
    estilo.aplicar()
    fig, ax = plt.subplots(figsize=(6.3, 2.9))
    for x, cond in enumerate(CONDICOES):
        g = por_rep[por_rep["condicao"] == cond]
        a = agregado[agregado["condicao"] == cond]
        if g.empty:
            continue
        desloc = np.linspace(-0.12, 0.12, len(g))
        ax.scatter(x + desloc, g["lat_p99_ms"], s=28, color=cor_condicao(cond),
                   marker=estilo.MARCADORES[x], edgecolor=estilo.SUPERFICIE, linewidth=1.5,
                   zorder=3, label=ROTULO_CONDICAO[cond])
        m, lo, hi = (float(a[c].iloc[0])
                     for c in ("lat_p99_ms", "lat_p99_ic_inf", "lat_p99_ic_sup"))
        ax.errorbar(x + 0.3, m, yerr=[[m - lo], [hi - m]], fmt="_", markersize=14,
                    color=estilo.TINTA_SECUNDARIA, linewidth=1.2, zorder=2)
        ax.annotate(f"{_br(m)} ms", xy=(x + 0.36, m), va="center", fontsize=7,
                    color=estilo.TINTA_SECUNDARIA)
    ax.set_xticks(range(len(CONDICOES)))
    ax.set_xticklabels([ROTULO_CURTO[c] for c in CONDICOES])
    ax.set_xlim(-0.5, len(CONDICOES) - 0.1)
    # Escala log pelo mesmo motivo da figura de distribuição.
    ax.set_yscale("log")
    topo = float(por_rep["lat_p99_ms"].max())
    ticks = [t for t in (10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000)
             if t <= max(30.0, topo * 2)]
    ax.set_yticks(ticks)
    ax.set_yticklabels([str(t) for t in ticks])
    ax.minorticks_off()
    ax.axhline(1e3 / 60, color=estilo.TINTA_TENUE, linewidth=1, linestyle=(0, (2, 2)), zorder=1)
    ax.annotate(f"prazo de {_br(1e3 / 60, 1)} ms", xy=(-0.45, 1e3 / 60), xytext=(0, 3),
                textcoords="offset points", fontsize=7, color=estilo.TINTA_TENUE)
    estilo.finalizar(ax, "p99 da latência de quadro por repetição (média e IC 95%)",
                     "Condição do hospedeiro", "p99 da latência (ms, escala log)", legenda=False)
    fig.tight_layout()
    return estilo.salvar(fig, destino)


# ---------------------------------------------------------------------------
# Tabelas e macros
# ---------------------------------------------------------------------------
def _tabela(destino: Path, legenda: str, rotulo: str, colunas: str, cabecalho: list[str],
            linhas: list[list[str]], tamanho: str = r"\small") -> Path:
    corpo = [
        "% Gerado por analysis/validacao_vm.py. Não editar à mão.",
        r"\begin{table}[H]", r"\centering", rf"\caption{{{legenda}}}", rf"\label{{{rotulo}}}",
        tamanho, rf"\begin{{tabular}}{{{colunas}}}", r"\toprule",
        " & ".join(cabecalho) + r" \\", r"\midrule",
        *[" & ".join(linha) + r" \\" for linha in linhas],
        r"\bottomrule", r"\end{tabular}", r"\end{table}",
    ]
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text("\n".join(corpo) + "\n", encoding="utf-8")
    return destino


def tabela_mecanismos(validacao: dict, destino: Path) -> Path:
    traduz = {"sim": "sim", "nao": "não", "info": "registro"}
    linhas = [[_escapar(i["descricao"]), traduz.get(i["resultado"], i["resultado"]),
               _escapar(i["evidencia"])] for i in validacao["itens"]]
    p = r">{\raggedright\arraybackslash}p"
    return _tabela(destino, "Validação dos mecanismos dentro da máquina virtual. Cada item "
                   "exercita o mecanismo e lê de volta o efeito.",
                   "tab:validacao-vm", f"{p}{{3.6cm}}{p}{{1.3cm}}{p}{{7.2cm}}",
                   ["Item", "Resultado", "Evidência"], linhas, tamanho=r"\scriptsize")


def tabela_ameacas(agregado: pd.DataFrame, destino: Path) -> Path:
    linhas = []
    for _, a in agregado.iterrows():
        linhas.append([
            ROTULO_CURTO[a["condicao"]], str(int(a["repeticoes"])), _br(a["lat_media_ms"]),
            f"{_br(a['lat_p99_ms'])} [{_br(a['lat_p99_ic_inf'])}; {_br(a['lat_p99_ic_sup'])}]",
            _br(a["prazos_perdidos_pct"], 1), _br(a["espera_fila_ms"], 3),
            _br(a["steal_pct"], 1), _br(a["psi_cpu_pct"], 1),
        ])
    p = r">{\raggedleft\arraybackslash}p"
    return _tabela(destino, "Baseline do servidor dentro da VM sob três condições do "
                   "hospedeiro. Médias entre repetições; IC de 95\\% por \\textit{bootstrap}.",
                   "tab:ameacas-vm",
                   rf">{{\raggedright\arraybackslash}}p{{2.0cm}}{p}{{0.6cm}}{p}{{1.2cm}}"
                   rf"{p}{{2.4cm}}{p}{{1.1cm}}{p}{{1.2cm}}{p}{{1.1cm}}{p}{{1.1cm}}",
                   ["Hospedeiro", "Rep.", "Latência média (ms)", "p99 (ms) [IC 95\\%]",
                    "Prazos perdidos (\\%)", "Espera na fila (ms por quadro)",
                    "Tempo roubado (\\%)", "PSI de CPU (\\%)"],
                   linhas, tamanho=r"\scriptsize")


def temperaturas_hospedeiro(dir_rodada: Path) -> dict[str, int]:
    """Temperatura máxima do pacote no hospedeiro, por condição.

    O convidado não enxerga sensores; por isso a temperatura vem do registro
    que o orquestrador faz no hospedeiro antes e depois de cada execução.
    """
    arq = dir_rodada / "hospedeiro.csv"
    if not arq.exists():
        return {}
    h = pd.read_csv(arq)
    maximo = h[["temp_ini_c", "temp_fim_c"]].max(axis=1)
    return {c: int(maximo[h["condicao"] == c].max()) for c in h["condicao"].unique()}


def macros(agregado: pd.DataFrame, validacao: dict, hospedeiro: dict, por_rep: pd.DataFrame,
           temp: dict[str, int], destino: Path) -> Path:
    """Números citados no texto, como comandos LaTeX. Nenhum vai à mão."""
    nome = {"ocioso": "Ocioso", "fora-da-vm": "ForaDaVM", "todas": "Todas"}
    m = {
        "VMRepeticoes": str(int(agregado["repeticoes"].min())),
        "VMDuracaoS": str(hospedeiro["desenho"]["duracao_s"]),
        "VMAquecimentoS": str(hospedeiro["desenho"]["aquecimento_s"]),
        "VMItensCriticos": str(validacao["resumo"]["criticos"]),
        "VMItensCriticosOk": str(validacao["resumo"]["criticos_ok"]),
        "VMCPUsHospedeiro": hospedeiro["afinidade_processo_vm"].replace(",", ", "),
        "VMGovernorHospedeiro": hospedeiro["governor"],
        "VMTurboDesligado": "sim" if hospedeiro["no_turbo"] == "1" else "não",
        "VMVirtualBox": hospedeiro["virtualbox"].split("r")[0],
        "VMRoubadoMaxPct": _br(float(agregado["steal_max_pct"].max()), 1),
        "VMCPUQuadroMinMs": _br(float(por_rep["cpu_por_quadro_ms"].min())),
        "VMCPUQuadroMaxMs": _br(float(por_rep["cpu_por_quadro_ms"].max())),
    }
    # Números que só existem na evidência textual de validar_convidado.sh.
    extrair = {
        "VMParcelaPesoAltoPct": ("cpu_weight_efeito", r"recebeu ([\d.,]+)%", 2),
        "VMCotaUsoCPUs": ("cpu_max_agregado", r"uso efetivo ([\d.,]+) CPUs", 2),
        "VMCotaThrottled": ("cpu_max_agregado", r"nr_throttled=(\d+)", 0),
    }
    por_id = {i["id"]: i for i in validacao["itens"]}
    for macro, (item, padrao, casas) in extrair.items():
        achado = re.search(padrao, por_id.get(item, {}).get("evidencia", ""))
        if achado:
            valor = achado.group(1).replace(",", ".")
            m[macro] = _br(float(valor), casas) if casas else valor
    if "sistema" in por_id:
        m["VMSistemaConvidado"] = por_id["sistema"]["evidencia"]
    ocioso = por_rep[por_rep["condicao"] == "ocioso"]
    if not ocioso.empty:
        m["VMCPUQuadroOciosoMin"] = _br(float(ocioso["cpu_por_quadro_ms"].min()))
        m["VMCPUQuadroOciosoMax"] = _br(float(ocioso["cpu_por_quadro_ms"].max()))
    m["VMIteracoesMin"] = str(int(por_rep["iteracoes_render"].min()))
    m["VMIteracoesMax"] = str(int(por_rep["iteracoes_render"].max()))
    # Fração dos quadros previstos na janela medida que o servidor chegou a
    # processar; abaixo de 100% significa atraso acumulado.
    previstos = hospedeiro["desenho"]["duracao_s"] * 60
    todas = por_rep[por_rep["condicao"] == "todas"]
    if not todas.empty:
        m["VMQuadrosTodasPct"] = _br(100.0 * float(todas["quadros"].mean()) / previstos, 0)
    if temp:
        m["VMTempMaxC"] = str(max(temp.values()))
    for _, a in agregado.iterrows():
        sufixo = nome[a["condicao"]]
        m[f"VMPnove{sufixo}"] = _br(a["lat_p99_ms"])
        m[f"VMMedia{sufixo}"] = _br(a["lat_media_ms"])
        m[f"VMPerdidos{sufixo}"] = _br(a["prazos_perdidos_pct"], 1)
        m[f"VMCVPnove{sufixo}"] = _br(a["lat_p99_cv_pct"], 1)
        m[f"VMCPUQuadro{sufixo}"] = _br(a["cpu_por_quadro_ms"])
        m[f"VMRoubado{sufixo}"] = _br(a["steal_pct"], 1)
        m[f"VMEspera{sufixo}"] = _br(a["espera_fila_ms"], 3)
        if a["condicao"] in temp:
            m[f"VMTempMax{sufixo}"] = str(temp[a["condicao"]])
    linhas = ["% Gerado por analysis/validacao_vm.py. Não editar à mão."]
    linhas += [rf"\newcommand{{\{k}}}{{{_escapar(v)}}}" for k, v in m.items()]
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return destino


def relatorio(dir_rodada: Path, agregado: pd.DataFrame, por_rep: pd.DataFrame,
              validacao: dict, hospedeiro: dict) -> Path:
    linhas = [
        f"# Validação da VM — `{dir_rodada.name}`", "",
        f"Hospedeiro: {hospedeiro['processador']}, {hospedeiro['sistema']}, kernel "
        f"{hospedeiro['kernel']}, governor `{hospedeiro['governor']}`, no_turbo "
        f"`{hospedeiro['no_turbo']}`, VirtualBox {hospedeiro['virtualbox']}, processo da VM "
        f"nas CPUs `{hospedeiro['afinidade_processo_vm']}`.", "",
        f"## Mecanismos do convidado: {validacao['resumo']['criticos_ok']} de "
        f"{validacao['resumo']['criticos']} itens críticos", "",
        "| Item | Crítico | Resultado | Evidência |", "|---|---|---|---|",
    ]
    for i in validacao["itens"]:
        linhas.append(f"| {i['descricao']} | {'sim' if i['critico'] else 'não'} | "
                      f"{i['resultado']} | {i['evidencia']} |")
    linhas += ["", "## Baseline sob três condições do hospedeiro", "",
               "| Condição | Rep. | Latência média (ms) | p99 (ms) [IC 95%] | CV do p99 (%) | "
               "Prazos perdidos (%) | Espera na fila (ms/quadro) | CPU por quadro (ms) | "
               "Tempo roubado (%) | PSI CPU (%) | Iterações de render |",
               "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for _, a in agregado.iterrows():
        linhas.append(
            f"| {ROTULO_CONDICAO[a['condicao']]} | {int(a['repeticoes'])} | "
            f"{_br(a['lat_media_ms'])} | {_br(a['lat_p99_ms'])} [{_br(a['lat_p99_ic_inf'])}; "
            f"{_br(a['lat_p99_ic_sup'])}] | {_br(a['lat_p99_cv_pct'], 1)} | "
            f"{_br(a['prazos_perdidos_pct'], 1)} | {_br(a['espera_fila_ms'], 3)} | "
            f"{_br(a['cpu_por_quadro_ms'])} | {_br(a['steal_pct'], 1)} | "
            f"{_br(a['psi_cpu_pct'], 1)} | "
            f"{a['iteracoes_render_min']}–{a['iteracoes_render_max']} |")
    linhas += ["", "## Por repetição", "",
               "| Condição | Rep. | Quadros | Média (ms) | p99 (ms) | Máx. (ms) | Perdidos (%) | "
               "Espera (ms/quadro) | CPU/quadro (ms) | Roubado (%) |",
               "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for _, r in por_rep.iterrows():
        linhas.append(
            f"| {r['condicao']} | {r['repeticao']} | {r['quadros']} | {_br(r['lat_media_ms'])} | "
            f"{_br(r['lat_p99_ms'])} | {_br(r['lat_max_ms'])} | "
            f"{_br(r['prazos_perdidos_pct'], 1)} | "
            f"{_br(r['espera_fila_ms'], 3)} | {_br(r['cpu_por_quadro_ms'])} | "
            f"{_br(r['steal_pct'], 1)} |")
    destino = dir_rodada / "relatorio.md"
    destino.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return destino


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("rodada", nargs="?", help="diretório ou nome em data/validacao-vm/")
    ap.add_argument("--saida", type=Path, default=RAIZ / "analysis")
    args = ap.parse_args()

    dir_rodada = resolver_rodada(args.rodada)
    arq_validacao = dir_rodada / "validacao" / "validacao.json"
    validacao = json.loads(arq_validacao.read_text(encoding="utf-8"))
    hospedeiro = json.loads((dir_rodada / "hospedeiro.json").read_text(encoding="utf-8"))
    quadros, execucoes = carregar(dir_rodada)
    por_rep = resumir(quadros, execucoes)
    agregado = agregar(por_rep)
    por_rep.to_csv(dir_rodada / "resumo-por-repeticao.csv", index=False)
    agregado.to_csv(dir_rodada / "resumo-por-condicao.csv", index=False)

    figs = args.saida / "figuras"
    tabs = args.saida / "tabelas"
    gerados = []
    gerados += figura_distribuicao(quadros, figs / "validacao-vm-latencia")
    gerados += figura_p99(por_rep, agregado, figs / "validacao-vm-p99")
    gerados.append(tabela_mecanismos(validacao, tabs / "validacao-vm-mecanismos.tex"))
    gerados.append(tabela_ameacas(agregado, tabs / "validacao-vm-ameacas.tex"))
    gerados.append(macros(agregado, validacao, hospedeiro, por_rep,
                          temperaturas_hospedeiro(dir_rodada), tabs / "validacao-vm-macros.tex"))
    gerados.append(relatorio(dir_rodada, agregado, por_rep, validacao, hospedeiro))

    print(f"rodada: {dir_rodada.name}")
    for g in gerados:
        print(f"  {g.relative_to(RAIZ) if g.is_relative_to(RAIZ) else g}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
