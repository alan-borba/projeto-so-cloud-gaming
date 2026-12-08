#!/usr/bin/env python3
"""Análise do teste complementar da cota (5º Entregável).

Lê a rodada do teste complementar (``config/complementar-cota.yaml``) e, como
referência, a coleta definitiva do 4º Entregável. Grava, para o artigo:

- ``article/tabelas/complementar-cota.tex``: desempenho e mecanismo por
  configuração;
- ``article/tabelas/complementar-macros.tex``: números do texto (prefixo
  ``\\Comp``);
e, em ``data/processed/<RUN>/``, os CSVs intermediários e a figura
complementar ``complementar-cota.pdf`` (distribuição acumulada da latência com
as duas cotas), que ficou fora do artigo por espaço.

É separado de ``gerar_resultados.py`` de propósito: aquele junta rodadas e fica
com a execução mais recente de cada repetição, o que trocaria as repetições do
``cpu_max`` da coleta definitiva pelas desta sessão.

As previsões e o critério foram registrados antes da coleta em
``docs/complementar-cota.md``.

Uso:
    .venv/bin/python analysis/gerar_complementar.py data/raw/<RUN_COMPLEMENTAR> \\
        --referencia data/raw/<RUN_DEFINITIVA> --fatia <arquivo com a fatia>
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "analysis" / "src"))
sys.path.insert(0, str(RAIZ / "analysis"))

import gerar_resultados as gr  # noqa: E402
from analise import estilo  # noqa: E402
from analise import inferencia as inf  # noqa: E402
from analise.estatistica import comparar  # noqa: E402
from analise.resumo_execucao import carregar_execucoes, marcar_sentinela  # noqa: E402

NIVEIS = (4, 8)
COTAS = ("cpu_max", "cpu_max_10ms")
NOME_COTA = {"nenhuma": "Base", "cpu_max": "Cem", "cpu_max_10ms": "Dez"}
ROTULO_COTA = {"cpu_max": "cota, período de 100 ms", "cpu_max_10ms": "cota, período de 10 ms"}
ROTULO_CURTO = {"nenhuma": "--", "cpu_max": "cota de 100 ms", "cpu_max_10ms": "cota de 10 ms"}
METRICAS = ["lat_media_ms", "lat_p99_ms", "perdidos_pct", "entregues_no_prazo_pct",
            "espera_ms", "espera_p99_ms", "preempcoes", "cpu_quadro_ms", "carga_cpus",
            "estrangulados_pct", "despertar_p99_ms"]
NOME_METRICA = {**gr.NOME_METRICA, "espera_p99_ms": "Esperapnovnove"}
CPUS_PARTICAO = 4
COTA_CPUS = 2.0          # 200% de uma CPU, nos dois perfis
LIMIAR_CLIFF_GRANDE = 0.474
ENTREGA_MINIMA_A = 99.0


# ---------------------------------------------------------------------------
# Modelo do pré-registro
# ---------------------------------------------------------------------------
def previsao_fluida(w: float, k: int, m: int = CPUS_PARTICAO, cota: float = COTA_CPUS) -> float:
    """Latência média prevista por (a): divisão justa com estrangulamento fluido.

    Enquanto não estrangulada, a carga consome c = (m - 1) + k/(k + 1) CPUs e
    gasta a cota numa fração t_u = cota/c do período; nesse trecho o servidor
    avança a 1/(k + 1) da velocidade e, no resto, sozinho.
    """
    c = (m - 1) + k / (k + 1)
    tu = min(1.0, cota / c)
    r = tu / (k + 1) + (1.0 - tu)
    return w / r


# ---------------------------------------------------------------------------
# Tabela e figura
# ---------------------------------------------------------------------------
def tabela(agg: pd.DataFrame, destino: Path) -> None:
    li = [
        "% Gerado por analysis/gerar_complementar.py. Não editar à mão.",
        r"\begin{table}[htb]", r"\centering",
        r"\caption{Teste complementar: cota de 200\% com período de 100 e de 10~ms, na mesma "
        r"sessão. Média das \CompRepeticoes{} repetições; IC de 95\% do p99 entre colchetes. "
        r"Espera e preempções por quadro; CPUs da carga e períodos estrangulados do "
        r"\texttt{cpu.stat}.}",
        r"\label{tab:complementar-cota}",
        r"\scriptsize", r"\setlength{\tabcolsep}{3.2pt}",
        r"\begin{tabular}{llrrrrrrrr}", r"\toprule",
        r" & & \multicolumn{4}{c}{Desempenho} & \multicolumn{4}{c}{Mecanismo} \\",
        r"\cmidrule(lr){3-6}\cmidrule(lr){7-10}",
        r" & & Média & p99 & Perdidos & Entrega & Espera & Preemp- & CPUs da & Estrang. \\",
        r"Contenção & Mitigação & (ms) & (ms) & (\%) & (\%) & (ms) & ções & carga & (\%) \\",
        r"\midrule",
    ]
    anterior = None
    for _, r in agg.iterrows():
        c = int(r["contencao"])
        if anterior is not None and c != anterior:
            li.append(r"\addlinespace")
        nivel = gr.rotulo_nivel(c) if c != anterior else ""
        anterior = c
        cg = r["mitigacao"] != "nenhuma"
        li.append(f"{nivel} & {ROTULO_CURTO[r['mitigacao']]} & {gr.br(r['lat_media_ms'], 2)} & "
                  f"{gr.com_ic(r, 'lat_p99_ms')} & {gr.br(r['perdidos_pct'], 1)} & "
                  f"{gr.br(r['entregues_no_prazo_pct'], 1)} & {gr.br(r['espera_ms'], 2)} & "
                  f"{gr.br(r['preempcoes'], 2)} & "
                  f"{gr.br(r['carga_cpus'], 2) if cg else '--'} & "
                  f"{gr.br(r['estrangulados_pct'], 1) if cg else '--'} \\\\")
    li += [r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    destino.write_text("\n".join(li) + "\n", encoding="utf-8")


def figura(quadros: pd.DataFrame, prazo: float, prev: dict, proc: Path) -> None:
    estilo.aplicar()
    fig, eixos = plt.subplots(1, 2, figsize=(6.4, 2.5), sharey=True)
    pontos = np.linspace(0, 100, 801)

    def curva(v):
        return np.percentile(v, pontos)

    base = quadros.loc[quadros["contencao"] == 0, "latencia_ms"].to_numpy()
    for ax, nivel, letra in zip(eixos, NIVEIS, "ab", strict=True):
        if base.size:
            ax.plot(curva(base), pontos, color=estilo.CINZA_CONTEXTO, linewidth=3.2,
                    label="baseline da sessão, sem carga", zorder=1)
        for m in COTAS:
            v = quadros.loc[(quadros["contencao"] == nivel) & (quadros["mitigacao"] == m),
                            "latencia_ms"].to_numpy()
            if v.size:
                ax.plot(curva(v), pontos, color=estilo.cor_de(m), linestyle=estilo.traco_de(m),
                        linewidth=1.6, label=ROTULO_COTA[m], zorder=2)
        lo, hi = prev[nivel]
        ax.axvspan(lo - 0.15, hi + 0.15, color=estilo.cor_de("cpu_max_10ms"), alpha=0.12,
                   linewidth=0, label="média prevista por (a) para 10 ms")
        ax.axvline(prazo, color=estilo.TINTA_TENUE, linestyle=":", linewidth=1)
        ax.text(prazo + 0.4, 50, f"prazo de {gr.br(prazo, 1)} ms", fontsize=7, rotation=90,
                ha="left", va="center", color=estilo.TINTA_SECUNDARIA)
        ax.set_xlim(8, 32)
        ax.set_ylim(0, 101)
        ax.xaxis.set_major_formatter(FuncFormatter(gr.virgula_eixo))
        ax.set_title(f"({letra}) {nivel} processos concorrentes", loc="left", fontsize=9,
                     color=estilo.TINTA_PRIMARIA)
        ax.set_xlabel("Latência de quadro (ms)")
    eixos[0].set_ylabel("Quadros acumulados (%)")
    h, lab = eixos[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="lower center", ncol=2, fontsize=7, bbox_to_anchor=(0.5, -0.12),
               handlelength=2.6)
    fig.tight_layout()
    # Fora do artigo, por espaço: fica com os CSVs da rodada, sem data de criação.
    fig.savefig(proc / "complementar-cota.pdf", format="pdf", bbox_inches="tight",
                metadata={"CreationDate": None})
    fig.savefig(proc / "complementar-cota.png", format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def rapidos(quadros: pd.DataFrame, limite: float) -> pd.DataFrame:
    """Quadros, por repetição, tão rápidos quanto o p99 do baseline da sessão.

    Resume a forma da distribuição acumulada: com a cota de 100 ms, parte dos
    quadros sai sem disputa; com a de 10 ms, a disputa se espalha por todos.
    """
    q = quadros.assign(rapido=quadros["latencia_ms"] <= limite)
    por_rep = (q.groupby(["contencao", "mitigacao", "repeticao"])["rapido"].mean() * 100
               ).rename("rapidos_pct").reset_index()
    return por_rep


# ---------------------------------------------------------------------------
# Macros
# ---------------------------------------------------------------------------
def gravar_macros(m: dict[str, str], destino: Path) -> None:
    li = ["% Gerado por analysis/gerar_complementar.py. Não editar à mão."]
    vistos = set()
    for k, v in m.items():
        nome = gr.nome_macro(k)
        assert nome not in vistos, f"macro repetida: {nome}"
        vistos.add(nome)
        li.append(f"\\newcommand{{\\{nome}}}{{{v}}}")
    destino.write_text("\n".join(li) + "\n", encoding="utf-8")


def kernel_hospedeiro(rodada: Path) -> str:
    arq = rodada / "hospedeiro" / "hospedeiro-inicio.json"
    if not arq.exists():
        return "--"
    d = json.loads(arq.read_text(encoding="utf-8"))
    for chave in ("kernel", "uname_r", "kernel_release"):
        if chave in d:
            return str(d[chave]).split("-")[0]
    return "--"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rodada", type=Path)
    ap.add_argument("--referencia", type=Path, default=None,
                    help="rodada definitiva do 4º Entregável, para W e a comparação de sessão")
    ap.add_argument("--fatia", type=Path, default=None,
                    help="arquivo com sched_cfs_bandwidth_slice_us lido no convidado")
    ap.add_argument("--artigo", type=Path, default=RAIZ / "article")
    ap.add_argument("--processados", type=Path, default=None)
    args = ap.parse_args()

    rodada = args.rodada if args.rodada.is_dir() else RAIZ / "data" / "raw" / str(args.rodada)
    proc = args.processados or RAIZ / "data" / "processed" / rodada.name
    proc.mkdir(parents=True, exist_ok=True)
    (args.artigo / "tabelas").mkdir(parents=True, exist_ok=True)

    por_exec, quadros = carregar_execucoes([rodada])
    por_exec = marcar_sentinela(por_exec)
    por_exec.to_csv(proc / "por-execucao.csv", index=False)
    ok = por_exec[por_exec["estado"] == "ok"].copy()
    chaves = ok[["rodada", "contencao", "mitigacao", "repeticao"]]
    quadros = quadros.merge(chaves, on=list(chaves.columns))
    prazo = float(ok["periodo_ms"].iloc[0])

    agg = inf.agregar(ok, METRICAS)
    agg["ordem"] = agg["mitigacao"].map(["nenhuma", *COTAS].index)
    agg = agg.sort_values(["contencao", "ordem"]).reset_index(drop=True)
    agg.to_csv(proc / "por-configuracao.csv", index=False)

    # --- referência: W e comparação de sessão ------------------------------
    ref_ok = pd.DataFrame()
    if args.referencia:
        ref_dir = (args.referencia if args.referencia.is_dir()
                   else RAIZ / "data" / "raw" / str(args.referencia))
        ref_exec, _ = carregar_execucoes([ref_dir])
        ref_ok = ref_exec[ref_exec["estado"] == "ok"].copy()
    if not ref_ok.empty:
        # Mesma definição do artigo: CPU por quadro com a CPU do servidor ocupada.
        w = float(ref_ok.loc[ref_ok["contencao"].isin([4, 8])
                             & ref_ok["mitigacao"].isin(["nenhuma", "afinidade"]),
                             "cpu_quadro_ms"].mean())
    else:
        w = float(ok.loc[ok["mitigacao"].isin(COTAS), "cpu_quadro_ms"].mean())

    prev = {4: (previsao_fluida(w, 1), previsao_fluida(w, 1)),
            8: (previsao_fluida(w, 1), previsao_fluida(w, 2))}
    pd.DataFrame([{"contencao": c, "k": k, "w_ms": w, "latencia_prevista_ms": previsao_fluida(w, k)}
                  for c, ks in ((4, (1,)), (8, (1, 2))) for k in ks]).to_csv(
        proc / "previsoes.csv", index=False)

    # --- testes: família de Holm com 4 comparações -------------------------
    linhas = []
    for c in NIVEIS:
        for met in ("lat_p99_ms", "entregues_no_prazo_pct"):
            r = comparar(inf.grupo(ok, c, "cpu_max_10ms", met), inf.grupo(ok, c, "cpu_max", met))
            r.update({"contencao": c, "metrica": met})
            linhas.append(r)
    testes = pd.DataFrame(linhas)
    if "p_valor" in testes:
        testes["p_holm"] = inf.holm(testes["p_valor"].fillna(1.0))
    testes.to_csv(proc / "testes.csv", index=False)

    sessao = []
    if not ref_ok.empty:
        for c, mit in ((0, "nenhuma"), (4, "cpu_max"), (8, "cpu_max")):
            for met in ("lat_p99_ms", "entregues_no_prazo_pct", "cpu_quadro_ms"):
                a, b = inf.grupo(ok, c, mit, met), inf.grupo(ref_ok, c, mit, met)
                r = comparar(a, b)
                r.update({"contencao": c, "mitigacao": mit, "metrica": met,
                          "media_sessao": float(np.mean(a)) if a.size else np.nan,
                          "media_referencia": float(np.mean(b)) if b.size else np.nan})
                sessao.append(r)
    sessao = pd.DataFrame(sessao)
    sessao.to_csv(proc / "sessao.csv", index=False)

    fase = gr.fase_cota(quadros)
    fase.to_csv(proc / "fase-cota.csv", index=False)
    hosp = gr.resumo_hospedeiro([rodada])

    tabela(agg, args.artigo / "tabelas" / "complementar-cota.tex")
    figura(quadros, prazo, prev, proc)
    limite_rapido = float(agg.loc[agg["contencao"] == 0, "lat_p99_ms"].iloc[0])
    rap = rapidos(quadros, limite_rapido)
    rap.to_csv(proc / "rapidos.csv", index=False)

    # --- veredito do pré-registro -----------------------------------------
    def valor(c, mit, met):
        sel = agg[(agg["contencao"] == c) & (agg["mitigacao"] == mit)]
        return float(sel[met].iloc[0]) if len(sel) else np.nan

    def teste(c, met):
        sel = testes[(testes["contencao"] == c) & (testes["metrica"] == met)]
        return sel.iloc[0] if len(sel) else pd.Series(dtype=float)

    t4 = teste(4, "lat_p99_ms")
    d4, p4 = t4.get("delta_cliff", np.nan), t4.get("p_holm", np.nan)
    p99_10, p99_100 = valor(4, "cpu_max_10ms", "lat_p99_ms"), valor(4, "cpu_max", "lat_p99_ms")
    entrega_10 = valor(4, "cpu_max_10ms", "entregues_no_prazo_pct")
    espera_10 = valor(4, "cpu_max_10ms", "espera_ms")
    if (p99_10 < prazo and d4 <= -LIMIAR_CLIFF_GRANDE and p4 < inf.ALFA
            and entrega_10 >= ENTREGA_MINIMA_A):
        veredito = "a"
    elif p99_10 >= p99_100 and abs(espera_10 - w) <= 0.25 * w:
        veredito = "b"
    else:
        veredito = "parcial"
    (proc / "veredito.txt").write_text(veredito + "\n", encoding="utf-8")

    # ------------------------------------------------------------- macros ---
    m: dict[str, str] = {}
    m["CompRodada"] = gr.escapar(rodada.name)
    m["CompExecucoes"] = str(len(por_exec))
    m["CompExecucoesOk"] = str(len(ok))
    m["CompFalhas"] = str(int((por_exec["estado"] != "ok").sum()))
    m["CompSinalizadas"] = str(int(ok["sinalizada"].sum()))
    m["CompConfiguracoes"] = str(int(ok.groupby(["contencao", "mitigacao"]).ngroups))
    m["CompRepeticoes"] = str(int(ok.groupby(["contencao", "mitigacao"]).size().min()))
    ini, fim, dur = gr.duracao_rodada(rodada)
    m["CompInicio"], m["CompFim"], m["CompDuracaoMin"] = ini, fim, gr.br(dur, 0)
    m["CompKernelHospedeiro"] = kernel_hospedeiro(rodada)
    if args.fatia and args.fatia.exists():
        fatia_us = float(args.fatia.read_text().split()[0])
        m["CompFatiaMs"] = gr.br(fatia_us / 1000, 0)
    if hosp.get("amostras"):
        m["CompTempMin"] = gr.br(hosp["temp_min"], 1)
        m["CompTempMax"] = gr.br(hosp["temp_max"], 1)
        m["CompOcupIrmaos"] = gr.br(hosp["ocup_irmaos_media"], 1)
        m["CompOcupEcores"] = gr.br(hosp["ocup_ecores_media"], 1)
    if "vs_max_ms" in hosp:
        m["CompVirtsyncMaxMs"] = gr.br(hosp["vs_max_ms"], 2)
    if "porteiro_p99" in hosp:
        m["CompPorteiroPnovnove"] = gr.br(hosp["porteiro_p99"], 2)
        m["CompPorteiroTentativas"] = str(hosp["porteiro_tentativas"])

    for _, r in agg.iterrows():
        c, mit = int(r["contencao"]), r["mitigacao"]
        pref = f"Comp{gr.NOME_NIVEL[c]}{NOME_COTA[mit]}"
        for met in METRICAS:
            if met not in r or pd.isna(r[met]):
                continue
            casas = 1 if met in ("perdidos_pct", "entregues_no_prazo_pct",
                                 "estrangulados_pct") else 2
            m[pref + NOME_METRICA[met]] = gr.br(r[met], casas)
        m[pref + "PnovnoveInf"] = gr.br(r["lat_p99_ms_inf"], 2)
        m[pref + "PnovnoveSup"] = gr.br(r["lat_p99_ms_sup"], 2)

    for _, r in testes.iterrows():
        pref = f"Comp{gr.NOME_NIVEL[int(r['contencao'])]}{NOME_METRICA[r['metrica']]}"
        m[pref + "Delta"] = gr.br(r.get("delta_cliff", np.nan), 2)
        m[pref + "Pholm"] = gr.rel_p(r.get("p_holm", np.nan))

    for _, r in sessao.iterrows():
        pref = (f"CompSessao{gr.NOME_NIVEL[int(r['contencao'])]}{NOME_COTA[r['mitigacao']]}"
                f"{NOME_METRICA[r['metrica']]}")
        m[pref + "Ref"] = gr.br(r["media_referencia"], 2)
        m[pref + "Dif"] = gr.br(r["media_sessao"] - r["media_referencia"], 2)
        m[pref + "P"] = gr.rel_p(r.get("p_valor", np.nan))

    for (c, mit), g in rap.groupby(["contencao", "mitigacao"]):
        if c > 0:
            m[f"Comp{gr.NOME_NIVEL[int(c)]}{NOME_COTA[mit]}Rapidos"] = gr.br(
                g["rapidos_pct"].mean(), 0)

    p99_sessao = sessao[sessao["metrica"] == "lat_p99_ms"] if not sessao.empty else sessao
    if not p99_sessao.empty:
        m["CompSessaoPnovnoveMaxDif"] = gr.br(
            (p99_sessao["media_sessao"] - p99_sessao["media_referencia"]).abs().max(), 2)
        m["CompSessaoPnovnoveMinP"] = gr.rel_p(p99_sessao["p_valor"].min())

    m["CompW"] = gr.br(w, 2)
    m["CompPrevQuatro"] = gr.br(prev[4][0], 1)
    m["CompPrevOitoMin"] = gr.br(prev[8][0], 1)
    m["CompPrevOitoMax"] = gr.br(prev[8][1], 1)
    m["CompPrevDoisW"] = gr.br(2 * w, 1)

    if not fase.empty and "maior_posicao_pct" in fase:
        for c in NIVEIS:
            f = fase[fase["contencao"] == c]
            if len(f) and f["maior_posicao_pct"].notna().any():
                m[f"CompFase{gr.NOME_NIVEL[c]}Maior"] = gr.br(f["maior_posicao_pct"].mean(), 0)
    m["CompVeredito"] = veredito

    gravar_macros(m, args.artigo / "tabelas" / "complementar-macros.tex")
    print(f"execucoes: {len(por_exec)} ({len(ok)} ok) | sinalizadas: {int(ok['sinalizada'].sum())}"
          f" | W = {w:.2f} ms | veredito: {veredito}")
    print(f"macros: {len(m)} | saidas em {args.artigo} e {proc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
