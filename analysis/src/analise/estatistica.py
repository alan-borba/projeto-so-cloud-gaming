"""Tratamento estatístico dos dados do experimento.

O roteiro pede média, mediana, desvio padrão, intervalo de confiança e os
percentis p95 e p99. Este módulo entrega tudo isso, com duas decisões que
merecem justificativa e vão para o texto do artigo:

**Intervalo de confiança por bootstrap.** A distribuição de tempo de quadro é
assimétrica e tem cauda pesada sob contenção, então o intervalo baseado na
normal subestimaria a incerteza justamente onde ela mais importa. O bootstrap
por percentis não assume forma da distribuição e vale igualmente para a média e
para o p99, que não tem fórmula fechada simples.

**A unidade da repetição é a repetição, não o quadro.** Os milhares de quadros
de uma mesma execução não são observações independentes: compartilham o mesmo
processo, a mesma temperatura e o mesmo sorteio de CPUs. Agregar primeiro por
repetição e só depois entre repetições evita o pseudo-replicamento, que
produziria intervalos de confiança absurdamente estreitos.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

PERCENTIS = (50, 95, 99)
CONFIANCA = 0.95
REAMOSTRAGENS = 10_000


def _rng(semente: int = 20262) -> np.random.Generator:
    return np.random.default_rng(semente)


def ic_bootstrap(valores, estatistica=np.mean, confianca: float = CONFIANCA,
                 reamostragens: int = REAMOSTRAGENS, semente: int = 20262
                 ) -> tuple[float, float, float]:
    """Estimativa pontual e intervalo de confiança por bootstrap de percentis.

    Devolve ``(valor, limite_inferior, limite_superior)``. Com menos de duas
    observações não há do que reamostrar e os limites vêm iguais ao valor, o
    que deixa a ausência de incerteza estimável visível no gráfico em vez de
    fingir precisão.
    """
    v = np.asarray(pd.Series(valores).dropna(), dtype=float)
    if v.size == 0:
        return (np.nan, np.nan, np.nan)
    ponto = float(estatistica(v))
    if v.size < 2:
        return (ponto, ponto, ponto)

    rng = _rng(semente)
    amostras = rng.choice(v, size=(reamostragens, v.size), replace=True)
    dist = np.apply_along_axis(estatistica, 1, amostras)
    alfa = (1 - confianca) / 2
    return (ponto, float(np.quantile(dist, alfa)), float(np.quantile(dist, 1 - alfa)))


def resumir_serie(valores) -> dict[str, float]:
    """Descritores de uma série: contagem, média, mediana, desvio e percentis."""
    v = pd.Series(valores).dropna().astype(float)
    if v.empty:
        return {"n": 0}
    d = {
        "n": int(v.size),
        "media": float(v.mean()),
        "mediana": float(v.median()),
        "desvio_padrao": float(v.std(ddof=1)) if v.size > 1 else 0.0,
        "minimo": float(v.min()),
        "maximo": float(v.max()),
    }
    for p in PERCENTIS:
        d[f"p{p}"] = float(np.percentile(v, p))
    d["cv"] = d["desvio_padrao"] / d["media"] if d["media"] else np.nan
    return d


def por_repeticao(quadros: pd.DataFrame, coluna: str,
                  chaves=("contencao", "mitigacao", "config_id", "repeticao")
                  ) -> pd.DataFrame:
    """Colapsa os quadros de cada repetição em uma linha de descritores.

    Este é o passo que torna a repetição a unidade de análise.
    """
    chaves = [c for c in chaves if c in quadros.columns]
    linhas = []
    for valores_chave, grupo in quadros.groupby(list(chaves), dropna=False):
        registro = dict(zip(chaves, valores_chave if isinstance(valores_chave, tuple)
                            else (valores_chave,), strict=True))
        registro.update(resumir_serie(grupo[coluna]))
        linhas.append(registro)
    return pd.DataFrame(linhas)


def entre_repeticoes(por_rep: pd.DataFrame, metricas=("media", "p50", "p95", "p99"),
                     chaves=("contencao", "mitigacao", "config_id")) -> pd.DataFrame:
    """Agrega as repetições, com intervalo de confiança por bootstrap.

    Para cada configuração e cada métrica devolve o valor médio entre
    repetições e os limites do intervalo de confiança.
    """
    chaves = [c for c in chaves if c in por_rep.columns]
    linhas = []
    for valores_chave, grupo in por_rep.groupby(list(chaves), dropna=False):
        registro = dict(zip(chaves, valores_chave if isinstance(valores_chave, tuple)
                            else (valores_chave,), strict=True))
        registro["repeticoes"] = int(len(grupo))
        for m in metricas:
            if m not in grupo.columns:
                continue
            ponto, lo, hi = ic_bootstrap(grupo[m])
            registro[m] = ponto
            registro[f"{m}_ic_inf"] = lo
            registro[f"{m}_ic_sup"] = hi
            registro[f"{m}_dp"] = float(grupo[m].std(ddof=1)) if len(grupo) > 1 else 0.0
        linhas.append(registro)
    return pd.DataFrame(linhas)


def comparar(grupo_a, grupo_b) -> dict[str, float]:
    """Compara duas configurações com teste não paramétrico e tamanho de efeito.

    Mann-Whitney U em vez de teste t: a distribuição de tempo de quadro é
    assimétrica e o t testaria uma média que não descreve bem a cauda.
    O tamanho de efeito acompanha o p-valor porque, com milhares de quadros,
    diferenças irrelevantes ficam estatisticamente significativas.
    """
    a = np.asarray(pd.Series(grupo_a).dropna(), dtype=float)
    b = np.asarray(pd.Series(grupo_b).dropna(), dtype=float)
    if a.size < 2 or b.size < 2:
        return {"n_a": int(a.size), "n_b": int(b.size)}

    u, p = stats.mannwhitneyu(a, b, alternative="two-sided")
    # Delta de Cliff derivado de U: probabilidade de um valor de A superar um de
    # B, reescalada para o intervalo -1 a 1. É interpretável sem supor normalidade.
    delta = 2 * u / (a.size * b.size) - 1
    return {
        "n_a": int(a.size), "n_b": int(b.size),
        "mediana_a": float(np.median(a)), "mediana_b": float(np.median(b)),
        "diferenca_medianas": float(np.median(a) - np.median(b)),
        "u": float(u), "p_valor": float(p),
        "delta_cliff": float(delta),
        "magnitude": _magnitude_cliff(abs(delta)),
    }


def _magnitude_cliff(d: float) -> str:
    """Limiares usuais para o delta de Cliff (Romano et al., 2006)."""
    if d < 0.147:
        return "desprezivel"
    if d < 0.33:
        return "pequena"
    if d < 0.474:
        return "media"
    return "grande"


def degradacao_relativa(referencia: float, observado: float) -> float:
    """Variação percentual de ``observado`` em relação a ``referencia``."""
    if not referencia:
        return float("nan")
    return 100.0 * (observado - referencia) / referencia


def taxa_prazos_perdidos(quadros: pd.DataFrame,
                         chaves=("contencao", "mitigacao", "repeticao")) -> pd.DataFrame:
    """Percentual de quadros que estouraram o prazo, por repetição.

    É a métrica mais próxima da experiência do jogador: um quadro atrasado é um
    engasgo visível, independentemente de quantos milissegundos atrasou.
    """
    chaves = [c for c in chaves if c in quadros.columns]
    agrupado = quadros.groupby(chaves, dropna=False)["perdeu_prazo"]
    return (agrupado.agg(quadros="size", perdidos="sum")
            .assign(perdidos_pct=lambda d: 100 * d["perdidos"] / d["quadros"])
            .reset_index())


def estabilidade_ambiente(sistema: pd.DataFrame) -> dict[str, float]:
    """Indicadores de que o ambiente se manteve estável durante a coleta.

    Se a frequência caiu ou a temperatura subiu ao longo da rodada, parte da
    variação atribuída ao tratamento é, na verdade, deriva do hospedeiro. Vale
    conferir antes de escrever a discussão.
    """
    if sistema.empty:
        return {}
    d = {}
    for coluna in ("temp_pkg_c", "freq_mhz"):
        if coluna in sistema.columns:
            v = sistema[coluna].dropna().astype(float)
            if not v.empty:
                d[f"{coluna}_media"] = float(v.mean())
                d[f"{coluna}_min"] = float(v.min())
                d[f"{coluna}_max"] = float(v.max())
                d[f"{coluna}_amplitude"] = float(v.max() - v.min())
    return d
