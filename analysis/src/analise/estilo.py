"""Estilo visual único para todas as figuras do artigo.

As figuras vão para um artigo SBC impresso em papel branco, então o desenho é
deliberadamente de tema único e claro, sem variante escura.

A paleta categórica é a de referência validada para daltonismo: as cores foram
escolhidas para que pares adjacentes permaneçam distinguíveis sob deuteranopia e
protanopia. A ordem dos slots é o mecanismo de segurança, não decoração, e por
isso as séries são atribuídas em ordem fixa, nunca cicladas.

Toda figura leva título, eixos rotulados e unidade explícita, como o roteiro do
projeto exige. Além da cor, cada série ganha um marcador ou um estilo de traço,
de modo que a identidade nunca dependa só de cor, o que também resolve a
impressão em preto e branco.
"""

from __future__ import annotations

import matplotlib as mpl
import matplotlib.pyplot as plt

# --- Paleta categórica validada (modo claro) --------------------------------
CORES = [
    "#2a78d6",  # 1 azul
    "#eb6834",  # 2 laranja
    "#1baf7a",  # 3 água
    "#eda100",  # 4 amarelo
    "#e87ba4",  # 5 magenta
    "#008300",  # 6 verde
    "#4a3aa7",  # 7 violeta
    "#e34948",  # 8 vermelho
]

SUPERFICIE = "#fcfcfb"
TINTA_PRIMARIA = "#0b0b0b"
TINTA_SECUNDARIA = "#52514e"
TINTA_TENUE = "#8a8984"
CINZA_CONTEXTO = "#b9b8b2"

# Estilos secundários de identidade: traço e marcador acompanham a cor para que
# a figura continue legível impressa em preto e branco.
TRACOS = ["-", "--", "-.", ":", (0, (3, 1, 1, 1)), (0, (5, 2)), (0, (1, 1)),
          (0, (4, 1, 1, 1, 1, 1))]
MARCADORES = ["o", "s", "^", "D", "v", "P", "X", "*"]

# Ordem fixa das mitigações. A cor segue a entidade, nunca a posição no gráfico:
# filtrar configurações não pode repintar as que sobraram.
# cpu_max_10ms (teste complementar do 5o Entregavel) fica no fim, para nao
# mudar a ordem nem as cores das mitigacoes da coleta definitiva.
ORDEM_MITIGACAO = ["nenhuma", "afinidade", "isolamento", "cpu_max", "cpu_weight", "prioridade",
                   "cpu_max_10ms"]

ROTULO_MITIGACAO = {
    "nenhuma": "sem mitigação",
    "afinidade": "afinidade de CPU",
    "isolamento": "isolamento de CPU",
    "cpu_max": "cota (cpu.max)",
    "cpu_weight": "peso (cpu.weight)",
    "prioridade": "prioridade (nice/RT)",
    "cpu_max_10ms": "cota de 10 ms (cpu.max)",
}


def cor_de(mitigacao: str) -> str:
    """Cor fixa de uma mitigação, estável entre figuras e entre filtros."""
    try:
        return CORES[ORDEM_MITIGACAO.index(mitigacao) % len(CORES)]
    except ValueError:
        return CINZA_CONTEXTO


def traco_de(mitigacao: str) -> str | tuple:
    try:
        return TRACOS[ORDEM_MITIGACAO.index(mitigacao) % len(TRACOS)]
    except ValueError:
        return "-"


def marcador_de(mitigacao: str) -> str:
    try:
        return MARCADORES[ORDEM_MITIGACAO.index(mitigacao) % len(MARCADORES)]
    except ValueError:
        return "o"


def rotulo(mitigacao: str) -> str:
    return ROTULO_MITIGACAO.get(mitigacao, mitigacao)


def aplicar() -> None:
    """Instala o estilo global. Chame uma vez antes de desenhar."""
    mpl.rcParams.update({
        "figure.figsize": (6.3, 3.6),   # largura de coluna dupla do SBC
        "figure.dpi": 150,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
        "savefig.facecolor": SUPERFICIE,
        "figure.facecolor": SUPERFICIE,
        "axes.facecolor": SUPERFICIE,

        "font.family": "sans-serif",
        "font.sans-serif": ["DejaVu Sans"],
        "font.size": 9,
        "axes.titlesize": 10,
        "axes.labelsize": 9,
        "legend.fontsize": 8,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,

        "text.color": TINTA_PRIMARIA,
        "axes.labelcolor": TINTA_SECUNDARIA,
        "xtick.color": TINTA_SECUNDARIA,
        "ytick.color": TINTA_SECUNDARIA,

        # Eixos e grade recessivos: a informação está nas marcas, não na moldura.
        "axes.edgecolor": CINZA_CONTEXTO,
        "axes.linewidth": 0.8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.color": "#e7e6e2",
        "grid.linewidth": 0.7,

        "lines.linewidth": 1.8,
        "lines.markersize": 4.5,

        "legend.frameon": False,
        "legend.handlelength": 2.2,

        "errorbar.capsize": 3,
    })


def finalizar(ax, titulo: str, eixo_x: str, eixo_y: str, legenda: bool = True,
              legenda_titulo: str | None = None) -> None:
    """Aplica título, rótulos de eixo com unidade e legenda.

    Uma série única não recebe caixa de legenda: o título já a nomeia.
    """
    ax.set_title(titulo, loc="left", pad=8, color=TINTA_PRIMARIA)
    ax.set_xlabel(eixo_x)
    ax.set_ylabel(eixo_y)
    if legenda and ax.get_legend_handles_labels()[0]:
        ax.legend(title=legenda_titulo, loc="best")


def salvar(fig, caminho, formatos=("pdf", "png")) -> list:
    """Grava a figura em PDF, para o artigo, e em PNG, para leitura rápida."""
    from pathlib import Path
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    gerados = []
    for fmt in formatos:
        destino = caminho.with_suffix(f".{fmt}")
        fig.savefig(destino, format=fmt)
        gerados.append(destino)
    plt.close(fig)
    return gerados
