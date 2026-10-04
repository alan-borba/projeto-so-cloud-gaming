"""Figuras do artigo.

Cada função devolve uma figura pronta e gravada. Todas seguem as exigências do
roteiro: título, eixos identificados, unidade explícita e descrição das
configurações analisadas.

Duas escolhas de desenho valem registro:

**Identidade nunca depende só de cor.** Cada mitigação tem cor, estilo de traço
e marcador próprios, e a cor segue a entidade, não a posição no gráfico. Filtrar
configurações não repinta as que sobraram, e o artigo continua legível impresso
em preto e branco.

**Nenhum gráfico usa dois eixos verticais.** Quando duas grandezas de escalas
diferentes precisam ser comparadas, elas viram duas figuras ou um gráfico de
dispersão, nunca dois eixos sobrepostos.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from analise import estilo

MS = 1000.0  # microssegundos por milissegundo


def _ordenar_mitigacoes(valores) -> list[str]:
    presentes = [m for m in estilo.ORDEM_MITIGACAO if m in set(valores)]
    return presentes + [m for m in sorted(set(valores)) if m not in presentes]


def _nota_rodape(fig, texto: str) -> None:
    if texto:
        fig.text(0.0, -0.06, texto, fontsize=6.5, color=estilo.TINTA_TENUE,
                 ha="left", va="top", transform=fig.transFigure)


def _eixo_categorico(ax, rotulos) -> None:
    """Rótulos de categoria girados, com margem inferior reservada.

    Em gráficos de categoria a procedência do dado vai para a legenda da figura
    no artigo, não para dentro da imagem: ali ela disputaria espaço com os
    rótulos girados e o resultado seria ilegível.
    """
    ax.set_xticks(np.arange(len(rotulos)))
    ax.set_xticklabels(rotulos, rotation=22, ha="right")
    ax.figure.subplots_adjust(bottom=0.30)


# ---------------------------------------------------------------------------
def ecdf_latencia(quadros: pd.DataFrame, destino: Path, contencao: int | None = None,
                  nota: str = "") -> list[Path]:
    """Distribuição acumulada da latência de quadro, uma curva por configuração.

    A ECDF é a forma certa para esta pergunta porque mostra a distribuição
    inteira. Uma barra de média esconderia exatamente o que interessa: a cauda,
    onde mora o engasgo que o jogador percebe.
    """
    estilo.aplicar()
    fig, ax = plt.subplots()

    dados = quadros if contencao is None else quadros[
        (quadros["contencao"] == contencao) | (quadros["contencao"] == 0)
    ]
    if dados.empty:
        plt.close(fig)
        return []

    periodo_ms = float(dados["periodo_us"].iloc[0]) / MS if "periodo_us" in dados.columns else None

    for (cont, mit), grupo in dados.groupby(["contencao", "mitigacao"], dropna=False):
        v = np.sort(grupo["latencia_us"].dropna().to_numpy(dtype=float)) / MS
        if v.size == 0:
            continue
        y = np.arange(1, v.size + 1) / v.size
        baseline = int(cont) == 0
        ax.plot(
            v, y,
            color=estilo.CINZA_CONTEXTO if baseline else estilo.cor_de(str(mit)),
            linestyle="-" if baseline else estilo.traco_de(str(mit)),
            linewidth=2.4 if baseline else 1.8,
            label="baseline, sem carga" if baseline else estilo.rotulo(str(mit)),
            zorder=2 if baseline else 3,
        )

    if periodo_ms:
        ax.axvline(periodo_ms, color=estilo.TINTA_TENUE, linewidth=1,
                   linestyle=(0, (2, 2)), zorder=1)
        ax.annotate(f"prazo de {periodo_ms:.1f} ms", xy=(periodo_ms, 0.06),
                    xytext=(4, 0), textcoords="offset points",
                    fontsize=7, color=estilo.TINTA_TENUE, va="bottom")

    ax.set_ylim(0, 1.02)
    ax.set_yticks([0, 0.25, 0.5, 0.75, 0.95, 1.0])
    ax.set_yticklabels(["0", "25", "50", "75", "95", "100"])
    titulo = "Distribuição acumulada da latência de quadro"
    if contencao is not None:
        titulo += f" sob {contencao} processos concorrentes"
    estilo.finalizar(ax, titulo, "Latência de quadro (ms)", "Quadros acumulados (%)",
                     legenda_titulo="Configuração")
    _nota_rodape(fig, nota)
    return estilo.salvar(fig, destino)


# ---------------------------------------------------------------------------
def percentis_com_ic(agregado: pd.DataFrame, destino: Path, nota: str = "") -> list[Path]:
    """Média, p95 e p99 por configuração, com intervalo de confiança.

    Três séries apenas, o limite seguro para que as cores permaneçam
    distinguíveis sob daltonismo em um gráfico de barras agrupadas.
    """
    estilo.aplicar()
    if agregado.empty:
        return []

    metricas = [("media", "média"), ("p95", "p95"), ("p99", "p99")]
    metricas = [(c, r) for c, r in metricas if c in agregado.columns]

    ordem = agregado.sort_values(["contencao", "mitigacao"])
    rotulos = [_rotulo_config(r) for _, r in ordem.iterrows()]
    x = np.arange(len(ordem))
    largura = 0.8 / len(metricas)

    fig, ax = plt.subplots(figsize=(6.9, 3.8))
    for i, (coluna, nome) in enumerate(metricas):
        desloc = (i - (len(metricas) - 1) / 2) * largura
        valores = ordem[coluna].to_numpy(dtype=float) / MS
        inf = ordem.get(f"{coluna}_ic_inf", ordem[coluna]).to_numpy(dtype=float) / MS
        sup = ordem.get(f"{coluna}_ic_sup", ordem[coluna]).to_numpy(dtype=float) / MS
        erro = np.vstack([np.maximum(valores - inf, 0), np.maximum(sup - valores, 0)])
        ax.bar(x + desloc, valores, largura * 0.92, label=nome,
               color=estilo.CORES[i], edgecolor=estilo.SUPERFICIE, linewidth=1.2, zorder=3)
        ax.errorbar(x + desloc, valores, yerr=erro, fmt="none",
                    ecolor=estilo.TINTA_SECUNDARIA, elinewidth=1, capsize=2.5, zorder=4)

    _eixo_categorico(ax, rotulos)
    estilo.finalizar(ax, "Latência de quadro por configuração, com intervalo de confiança de 95%",
                     "", "Latência de quadro (ms)", legenda_titulo="Estatística")
    return estilo.salvar(fig, destino)


def _cor_da_configuracao(linha) -> str:
    """Cor da barra de uma configuração: o baseline é contexto, o resto é entidade."""
    if int(linha["contencao"]) == 0:
        return estilo.CINZA_CONTEXTO
    return estilo.cor_de(str(linha["mitigacao"]))


def _rotulo_config(linha) -> str:
    """Rótulo curto de uma configuração para o eixo categórico.

    Uma linha só, de propósito: rótulos em duas linhas, girados, colidiam com a
    nota de rodapé e entre si.
    """
    if int(linha["contencao"]) == 0:
        return "baseline"
    return f"{estilo.rotulo(str(linha['mitigacao']))} ({int(linha['contencao'])})"


# ---------------------------------------------------------------------------
def serie_temporal(quadros: pd.DataFrame, destino: Path, repeticao: int = 1,
                   nota: str = "") -> list[Path]:
    """Latência de quadro ao longo de uma execução, uma linha por configuração.

    Mostra que a degradação é sustentada e não um transiente inicial, e revela
    a estrutura em dentes de serra do estrangulamento por cota, que a
    distribuição acumulada esconde.
    """
    estilo.aplicar()
    dados = quadros[quadros["repeticao"] == repeticao]
    if dados.empty:
        return []

    fig, ax = plt.subplots(figsize=(6.9, 3.4))
    for (cont, mit), grupo in dados.groupby(["contencao", "mitigacao"], dropna=False):
        g = grupo.sort_values("t_inicio_us")
        baseline = int(cont) == 0
        ax.plot(g["t_inicio_us"] / 1e6, g["latencia_us"] / MS,
                color=estilo.CINZA_CONTEXTO if baseline else estilo.cor_de(str(mit)),
                linewidth=0.9, alpha=0.95,
                label="baseline, sem carga" if baseline else estilo.rotulo(str(mit)))

    estilo.finalizar(ax, f"Latência de quadro ao longo da execução (repetição {repeticao})",
                     "Tempo desde o início da medição (s)", "Latência de quadro (ms)",
                     legenda_titulo="Configuração")
    _nota_rodape(fig, nota or "Período de aquecimento já descartado.")
    return estilo.salvar(fig, destino)


# ---------------------------------------------------------------------------
def espera_runqueue(por_rep: pd.DataFrame, destino: Path, nota: str = "") -> list[Path]:
    """Tempo médio de espera na fila de execução, por quadro e por configuração.

    Esta é a figura do mecanismo. Ela não mostra o sintoma, mostra a causa: o
    tempo que o processo do servidor passou pronto para executar, esperando o
    escalonador lhe dar uma CPU. Série única, então não há legenda: o título
    nomeia a grandeza.
    """
    estilo.aplicar()
    if por_rep.empty:
        return []

    agg = (por_rep.groupby(["contencao", "mitigacao"], dropna=False)["media"]
           .agg(["mean", "std", "count"]).reset_index()
           .sort_values(["contencao", "mitigacao"]))
    rotulos = [_rotulo_config(r) for _, r in agg.iterrows()]
    valores = agg["mean"].to_numpy(dtype=float) / MS
    erro = np.nan_to_num(agg["std"].to_numpy(dtype=float)) / MS

    # Emphasis: a configuração sem mitigação sob carga é o ponto da figura; as
    # demais são contexto.
    cores = [
        estilo.CORES[7] if (int(r["contencao"]) > 0 and r["mitigacao"] == "nenhuma")
        else (estilo.CINZA_CONTEXTO if int(r["contencao"]) == 0 else estilo.CORES[0])
        for _, r in agg.iterrows()
    ]

    fig, ax = plt.subplots(figsize=(6.5, 3.4))
    x = np.arange(len(agg))
    ax.bar(x, valores, 0.62, color=cores, edgecolor=estilo.SUPERFICIE, linewidth=1.2, zorder=3)
    ax.errorbar(x, valores, yerr=erro, fmt="none", ecolor=estilo.TINTA_SECUNDARIA,
                elinewidth=1, capsize=2.5, zorder=4)
    for xi, v in zip(x, valores, strict=True):
        ax.annotate(f"{v:.2f}", xy=(xi, v), xytext=(0, 3), textcoords="offset points",
                    ha="center", fontsize=7, color=estilo.TINTA_SECUNDARIA)

    _eixo_categorico(ax, rotulos)
    estilo.finalizar(ax, "Espera na fila de execução do escalonador, por quadro",
                     "", "Espera na runqueue (ms/quadro)", legenda=False)
    return estilo.salvar(fig, destino)


# ---------------------------------------------------------------------------
def prazos_perdidos(taxas: pd.DataFrame, destino: Path, nota: str = "") -> list[Path]:
    """Percentual de quadros que estouraram o prazo, por configuração."""
    estilo.aplicar()
    if taxas.empty:
        return []

    agg = (taxas.groupby(["contencao", "mitigacao"], dropna=False)["perdidos_pct"]
           .agg(["mean", "std"]).reset_index().sort_values(["contencao", "mitigacao"]))
    rotulos = [_rotulo_config(r) for _, r in agg.iterrows()]
    valores = agg["mean"].to_numpy(dtype=float)
    erro = np.nan_to_num(agg["std"].to_numpy(dtype=float))

    fig, ax = plt.subplots(figsize=(6.5, 3.4))
    x = np.arange(len(agg))
    cores = [_cor_da_configuracao(r) for _, r in agg.iterrows()]
    ax.bar(x, valores, 0.62, color=cores, edgecolor=estilo.SUPERFICIE, linewidth=1.2, zorder=3)
    ax.errorbar(x, valores, yerr=erro, fmt="none", ecolor=estilo.TINTA_SECUNDARIA,
                elinewidth=1, capsize=2.5, zorder=4)
    for xi, v in zip(x, valores, strict=True):
        ax.annotate(f"{v:.1f}%", xy=(xi, v), xytext=(0, 3), textcoords="offset points",
                    ha="center", fontsize=7, color=estilo.TINTA_SECUNDARIA)

    _eixo_categorico(ax, rotulos)
    ax.set_ylim(0, max(105, float(np.nanmax(valores + erro)) * 1.15) if len(valores) else 100)
    estilo.finalizar(ax, "Quadros que estouraram o prazo de renderização", "",
                     "Prazos perdidos (% dos quadros)", legenda=False)
    return estilo.salvar(fig, destino)


# ---------------------------------------------------------------------------
def mecanismo_versus_latencia(por_rep_espera: pd.DataFrame, por_rep_frame: pd.DataFrame,
                              destino: Path, nota: str = "") -> list[Path]:
    """Espera na runqueue contra p99 da latência, um ponto por repetição.

    É a figura que fecha o argumento do artigo: se os pontos se alinham, a
    espera na fila de execução explica a cauda da latência, e a explicação
    deixa de ser conjectura.

    Formas de dispersão exigem que todos os pares de cor sejam distinguíveis,
    não apenas os adjacentes, então aqui o teto é de três cores: as demais
    configurações caem em "outras". O trio usado fica na faixa de alerta para
    deuteranopia, o que é aceitável porque cada série também tem um marcador
    próprio e os mesmos números aparecem em tabela no artigo.
    """
    estilo.aplicar()
    chaves = ["contencao", "mitigacao", "repeticao"]
    faltantes = [c for c in chaves
                 if c not in por_rep_espera.columns or c not in por_rep_frame.columns]
    if faltantes or por_rep_espera.empty or por_rep_frame.empty:
        return []

    juntos = por_rep_espera[chaves + ["media"]].merge(
        por_rep_frame[chaves + ["p99"]], on=chaves,
        suffixes=("_espera", "_frame"))
    if juntos.empty:
        return []

    destaque = ["nenhuma", "isolamento", "cpu_weight"]
    fig, ax = plt.subplots(figsize=(6.0, 3.8))

    for grupo_nome, grupo in juntos.groupby(["contencao", "mitigacao"], dropna=False):
        cont, mit = grupo_nome
        if int(cont) == 0:
            cor, marcador, rot = estilo.CINZA_CONTEXTO, "o", "baseline, sem carga"
        elif str(mit) in destaque:
            # Cor e marcador vêm da entidade, não da posição na lista: a mesma
            # mitigação precisa ter a mesma cor em todas as figuras do artigo.
            cor = estilo.cor_de(str(mit))
            marcador = estilo.marcador_de(str(mit))
            rot = estilo.rotulo(str(mit))
        else:
            cor, marcador, rot = estilo.TINTA_TENUE, ".", "outras mitigações"
        ax.scatter(grupo["media"] / MS, grupo["p99"] / MS, s=42, color=cor, marker=marcador,
                   edgecolor=estilo.SUPERFICIE, linewidth=1.0, label=rot, zorder=3)

    # Deduplica a legenda sem perder a ordem de plotagem.
    alcas, nomes = ax.get_legend_handles_labels()
    vistos, alcas_u, nomes_u = set(), [], []
    for a, n in zip(alcas, nomes, strict=True):
        if n not in vistos:
            vistos.add(n)
            alcas_u.append(a)
            nomes_u.append(n)
    ax.legend(alcas_u, nomes_u, title="Configuração", loc="best")

    estilo.finalizar(ax, "Espera na runqueue explica a cauda da latência de quadro",
                     "Espera média na runqueue (ms/quadro)", "p99 da latência de quadro (ms)",
                     legenda=False)
    _nota_rodape(fig, nota or "Um ponto por repetição.")
    return estilo.salvar(fig, destino)


# ---------------------------------------------------------------------------
def pressao_cpu(sistema: pd.DataFrame, destino: Path, nota: str = "") -> list[Path]:
    """Pressão de CPU (PSI) por configuração, em fração do tempo de amostragem."""
    estilo.aplicar()
    if sistema.empty or "psi_cpu_some_us" not in sistema.columns:
        return []

    agg = (sistema.groupby(["contencao", "mitigacao"], dropna=False)["psi_cpu_some_us"]
           .mean().reset_index().sort_values(["contencao", "mitigacao"]))
    # A amostra cobre um intervalo conhecido; a pressão vira percentual dele.
    intervalo_us = 0.2 * 1e6
    valores = 100 * agg["psi_cpu_some_us"].to_numpy(dtype=float) / intervalo_us
    rotulos = [_rotulo_config(r) for _, r in agg.iterrows()]
    cores = [_cor_da_configuracao(r) for _, r in agg.iterrows()]

    fig, ax = plt.subplots(figsize=(6.5, 3.2))
    x = np.arange(len(agg))
    ax.bar(x, valores, 0.62, color=cores, edgecolor=estilo.SUPERFICIE, linewidth=1.2, zorder=3)
    _eixo_categorico(ax, rotulos)
    estilo.finalizar(ax, "Pressão de CPU do sistema (PSI, linha some)", "",
                     "Tempo sob pressão (% do intervalo)", legenda=False)
    return estilo.salvar(fig, destino)
