"""Inferência sobre as repetições: agregação, testes e critérios das hipóteses.

O plano de análise foi fixado antes da coleta definitiva:

- unidade de análise: a repetição (``resumo_execucao``);
- estimativa por configuração: média dos resumos das repetições, com IC de 95%
  por bootstrap percentil (10 000 reamostragens, semente 20262);
- comparações: Mann–Whitney bilateral e delta de Cliff, com correção de Holm
  dentro de cada família (RQ1, RQ2 e H2), para o p99 da latência e para a
  entrega no prazo;
- H1: nos níveis 4 e 8 sem mitigação, a razão entre a degradação relativa do
  p99 e a da média precisa ter IC acima de 1;
- H2: nos níveis 4 e 8, o p99 com isolamento precisa ser menor que com
  cpu.weight, com efeito grande, e a espera na fila também menor;
- recuperação (RQ2): fração da perda do p99 (ou da entrega) que a mitigação
  devolve, com IC por bootstrap.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .estatistica import REAMOSTRAGENS, comparar, ic_bootstrap

SEMENTE = 20262
ALFA = 0.05
NIVEIS_CONTENCAO = (2, 4, 8)
MITIGACOES = ("afinidade", "isolamento", "cpu_max", "cpu_weight", "prioridade")


def holm(pvalores) -> np.ndarray:
    """P-valores ajustados pelo procedimento sequencial de Holm (1979)."""
    p = np.asarray(pvalores, dtype=float)
    m = p.size
    ordem = np.argsort(p)
    ajust = np.empty(m)
    acumulado = 0.0
    for posicao, i in enumerate(ordem):
        acumulado = max(acumulado, min(1.0, (m - posicao) * p[i]))
        ajust[i] = acumulado
    return ajust


def grupo(d: pd.DataFrame, contencao: int, mitigacao: str, metrica: str) -> np.ndarray:
    sel = d[(d["contencao"] == contencao) & (d["mitigacao"] == mitigacao)]
    return sel[metrica].dropna().to_numpy(dtype=float)


def agregar(d: pd.DataFrame, metricas: list[str]) -> pd.DataFrame:
    """Média entre repetições e IC 95% por configuração."""
    linhas = []
    for (c, m), g in d.groupby(["contencao", "mitigacao"], sort=False):
        linha = {"contencao": c, "mitigacao": m, "repeticoes": len(g)}
        for met in metricas:
            ponto, lo, hi = ic_bootstrap(g[met], semente=SEMENTE)
            linha[met] = ponto
            linha[f"{met}_inf"] = lo
            linha[f"{met}_sup"] = hi
            linha[f"{met}_dp"] = float(g[met].std(ddof=1)) if len(g) > 1 else 0.0
        linhas.append(linha)
    return pd.DataFrame(linhas)


def familia(d: pd.DataFrame, nome: str, pares, metrica: str) -> pd.DataFrame:
    """Compara pares de configurações e ajusta os p-valores por Holm.

    ``pares`` é uma lista de ((contencao, mitigacao), (contencao, mitigacao)).
    O delta de Cliff é positivo quando a primeira configuração tende a ter
    valores maiores.
    """
    linhas = []
    for a, b in pares:
        r = comparar(grupo(d, *a, metrica), grupo(d, *b, metrica))
        r.update({"familia": nome, "metrica": metrica,
                  "contencao_a": a[0], "mitigacao_a": a[1],
                  "contencao_b": b[0], "mitigacao_b": b[1]})
        linhas.append(r)
    df = pd.DataFrame(linhas)
    if "p_valor" in df:
        df["p_holm"] = holm(df["p_valor"].fillna(1.0))
        df["significativo"] = df["p_holm"] < ALFA
    return df


def familias(d: pd.DataFrame, niveis_h2=(4, 8)) -> pd.DataFrame:
    """As três famílias do plano, para p99 e entrega no prazo; H2 também na espera."""
    rq1 = [((c, "nenhuma"), (0, "nenhuma")) for c in NIVEIS_CONTENCAO]
    rq2 = [((c, m), (c, "nenhuma")) for c in NIVEIS_CONTENCAO for m in MITIGACOES]
    h2 = [((c, "isolamento"), (c, "cpu_weight")) for c in niveis_h2]
    partes = []
    for metrica in ("lat_p99_ms", "entregues_no_prazo_pct"):
        partes.append(familia(d, "RQ1", rq1, metrica))
        partes.append(familia(d, "RQ2", rq2, metrica))
        partes.append(familia(d, "H2", h2, metrica))
    partes.append(familia(d, "H2", h2, "espera_ms"))
    return pd.concat(partes, ignore_index=True)


def _boot_medias(valores: np.ndarray, rng: np.random.Generator, b: int) -> np.ndarray:
    idx = rng.integers(0, valores.size, size=(b, valores.size))
    return valores[idx].mean(axis=1)


def razao_h1(d: pd.DataFrame, contencao: int, b: int = REAMOSTRAGENS) -> dict:
    """Δrel(p99) / Δrel(média), com IC por bootstrap das repetições."""
    p99_0 = grupo(d, 0, "nenhuma", "lat_p99_ms")
    med_0 = grupo(d, 0, "nenhuma", "lat_media_ms")
    p99_c = grupo(d, contencao, "nenhuma", "lat_p99_ms")
    med_c = grupo(d, contencao, "nenhuma", "lat_media_ms")
    if min(p99_0.size, p99_c.size) < 2:
        return {"contencao": contencao}

    def razao(p0, m0, pc, mc):
        dp, dm = pc / p0 - 1, mc / m0 - 1
        return np.where(np.abs(dm) > 1e-12, dp / dm, np.nan)

    ponto = float(razao(p99_0.mean(), med_0.mean(), p99_c.mean(), med_c.mean()))
    rng = np.random.default_rng(SEMENTE)
    # As repetições do baseline e do nível são reamostradas por índice, para
    # manter juntos o p99 e a média de cada execução.
    i0 = rng.integers(0, p99_0.size, size=(b, p99_0.size))
    ic = rng.integers(0, p99_c.size, size=(b, p99_c.size))
    dist = razao(p99_0[i0].mean(1), med_0[i0].mean(1), p99_c[ic].mean(1), med_c[ic].mean(1))
    dist = dist[np.isfinite(dist)]
    return {
        "contencao": contencao,
        "deg_p99_pct": 100 * (p99_c.mean() / p99_0.mean() - 1),
        "deg_media_pct": 100 * (med_c.mean() / med_0.mean() - 1),
        "razao": ponto,
        "razao_inf": float(np.quantile(dist, 0.025)) if dist.size else np.nan,
        "razao_sup": float(np.quantile(dist, 0.975)) if dist.size else np.nan,
    }


def recuperacao(d: pd.DataFrame, contencao: int, mitigacao: str, metrica: str,
                b: int = REAMOSTRAGENS) -> dict:
    """Fração da perda recuperada: (sem mitigação − mitigação) / (sem mitigação − baseline).

    Vale 1 quando a mitigação devolve o baseline e 0 quando não muda nada.
    Para a entrega no prazo (maior é melhor) o sinal se inverte naturalmente,
    porque numerador e denominador trocam de sinal juntos.
    """
    base = grupo(d, 0, "nenhuma", metrica)
    sem = grupo(d, contencao, "nenhuma", metrica)
    mit = grupo(d, contencao, mitigacao, metrica)
    if min(base.size, sem.size, mit.size) < 2:
        return {}
    perda = sem.mean() - base.mean()
    if abs(perda) < 1e-9:
        return {"recuperacao": np.nan, "recuperacao_inf": np.nan, "recuperacao_sup": np.nan}
    ponto = (sem.mean() - mit.mean()) / perda
    rng = np.random.default_rng(SEMENTE)
    bb, bs, bm = (_boot_medias(x, rng, b) for x in (base, sem, mit))
    den = bs - bb
    dist = np.where(np.abs(den) > 1e-12, (bs - bm) / den, np.nan)
    dist = dist[np.isfinite(dist)]
    return {"recuperacao": float(ponto),
            "recuperacao_inf": float(np.quantile(dist, 0.025)),
            "recuperacao_sup": float(np.quantile(dist, 0.975))}


def avaliar_h2(testes: pd.DataFrame, niveis=(4, 8)) -> pd.DataFrame:
    """Aplica o critério de H2 por nível a partir da família H2."""
    linhas = []
    for c in niveis:
        sel = testes[(testes["familia"] == "H2") & (testes["contencao_a"] == c)]
        p99 = sel[sel["metrica"] == "lat_p99_ms"].iloc[0]
        esp = sel[sel["metrica"] == "espera_ms"].iloc[0]
        menor_p99 = p99["mediana_a"] < p99["mediana_b"] and p99["significativo"]
        grande = p99["magnitude"] == "grande"
        menor_espera = esp["mediana_a"] < esp["mediana_b"] and esp["significativo"]
        linhas.append({"contencao": c, "p99_menor": bool(menor_p99), "efeito_grande": bool(grande),
                       "delta_cliff": p99["delta_cliff"], "espera_menor": bool(menor_espera),
                       "sustentada": bool(menor_p99 and grande and menor_espera)})
    return pd.DataFrame(linhas)
