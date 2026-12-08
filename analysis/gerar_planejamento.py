#!/usr/bin/env python3
"""Gera tabelas e figura do planejamento sem depender de uma coleta."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import yaml
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "analysis" / "src"))
sys.path.insert(0, str(RAIZ))

from analise import estilo, tabelas  # noqa: E402

from scripts.lib.expandir_plano import estimar_duracao, montar_plano  # noqa: E402


def carregar_yaml(caminho: Path) -> dict[str, Any]:
    with caminho.open(encoding="utf-8") as arquivo:
        conteudo = yaml.safe_load(arquivo)
    if not isinstance(conteudo, dict):
        raise SystemExit(f"{caminho}: esperado um mapeamento YAML")
    return conteudo


def resumo_desenho(config: dict[str, Any], vm: dict[str, Any]) -> dict[str, Any]:
    execucoes, _ = montar_plano(config)
    configuracoes = {execucao["config_id"] for execucao in execucoes}
    segundos = estimar_duracao(config, len(execucoes))
    workload = config["workload"]
    return {
        "fatores": config["fatores"],
        "configuracoes": len(configuracoes),
        "repeticoes": config["repeticoes"],
        "execucoes": len(execucoes),
        "aleatorizado": bool(config.get("aleatorizar", True)),
        "semente": config.get("semente"),
        "duracao_estimada_min": round(segundos / 60, 1),
        "planejamento": {
            "duracao_s": workload["duracao_s"],
            "aquecimento_s": workload["aquecimento_s"],
            "resfriamento_s": config["execucao"]["resfriamento_s"],
            "fps": workload["fps"],
            "trabalho_ms": workload["trabalho_ms"],
            "iteracoes": f"{workload['iteracoes_render']}/{workload['iteracoes_encode']}",
            "particao_cpus": vm["experimento"]["particao_cpus"],
        },
    }


def gerar_parametros(config: dict[str, Any], vm: dict[str, Any], desenho: dict[str, Any],
                     destino: Path) -> Path:
    """Centraliza no LaTeX os números derivados do desenho."""
    fps = float(config["workload"]["fps"])
    periodo_ms = 1000.0 / fps
    particao = str(vm["experimento"]["particao_cpus"]).split(",")
    comandos = {
        "TaxaQuadros": f"{fps:g}",
        "PeriodoQuadroMs": f"{periodo_ms:.1f}".replace(".", ","),
        "NivelControle": str(config["fatores"]["contencao"][1]),
        "NivelSaturado": str(config["fatores"]["contencao"][2]),
        "NivelSobrecarga": str(config["fatores"]["contencao"][3]),
        "NMitigacoesComNenhuma": str(len(config["fatores"]["mitigacao"])),
        "NRepeticoes": str(config["repeticoes"]),
        "NConfiguracoes": str(desenho["configuracoes"]),
        "NExecucoes": str(desenho["execucoes"]),
        "DuracaoEstimadaMin": str(desenho["duracao_estimada_min"]).replace(".", ","),
        "NCPUsParticao": str(len(particao)),
        "NCPUsInstrumentacao": str(
            len(str(vm["experimento"]["cpus_instrumentacao"]).split(","))
        ),
        "IntervaloAmostragemS": str(config["coleta"]["intervalo_s"]).replace(".", ","),
    }
    linhas = ["% Gerado por analysis/gerar_planejamento.py. Não editar à mão."]
    linhas.extend(f"\\newcommand{{\\{nome}}}{{{valor}}}" for nome, valor in comandos.items())
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("w", encoding="utf-8", newline="\n") as arquivo:
        arquivo.write("\n".join(linhas) + "\n")
    return destino


def _caixa(ax, x: float, y: float, largura: float, altura: float, texto: str,
           cor: str = "#ffffff", contorno: str = "#4d4d4d", tamanho: int = 8) -> None:
    caixa = FancyBboxPatch(
        (x, y), largura, altura,
        boxstyle="round,pad=0.02,rounding_size=0.015",
        facecolor=cor,
        edgecolor=contorno,
        linewidth=1.0,
    )
    ax.add_patch(caixa)
    ax.text(x + largura / 2, y + altura / 2, texto, ha="center", va="center", fontsize=tamanho)


def gerar_arquitetura(vm: dict[str, Any], destino: Path) -> Path:
    """Desenha as camadas e deixa cliente/instrumentação fora da partição."""
    estilo.aplicar()
    fig, ax = plt.subplots(figsize=(7.0, 4.8))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 7)
    ax.axis("off")

    host = Rectangle((0.25, 0.25), 9.5, 6.45, facecolor="#f1f1ef", edgecolor="#333333")
    ax.add_patch(host)
    ax.text(0.45, 6.4, f"Hospedeiro — {vm['hospedeiro']['processador']}", fontsize=9, weight="bold")

    hipervisor = Rectangle((0.6, 0.65), 8.8, 5.3, facecolor="#e5edf7", edgecolor="#2a78d6")
    ax.add_patch(hipervisor)
    ax.text(0.8, 5.68, f"{vm['hospedeiro']['hipervisor']}", fontsize=9, weight="bold")

    convidado = Rectangle((0.95, 1.0), 8.1, 4.3, facecolor="#fafafa", edgecolor="#4d4d4d")
    ax.add_patch(convidado)
    ax.text(1.15, 5.02, vm["vm"]["sistema_convidado"], fontsize=8, weight="bold")

    particao = Rectangle((1.25, 1.45), 5.15, 2.9, facecolor="#fff3d6", edgecolor="#eda100")
    ax.add_patch(particao)
    ax.text(1.45, 4.08, "Partição experimental — vCPUs 0,1,2,3", fontsize=8, weight="bold")

    # Larguras e fontes dimensionadas para nenhum texto encostar na borda da caixa.
    _caixa(ax, 1.45, 2.55, 2.05, 0.9, "Servidor\nCloud Gaming\nvCPUs 0–3", "#e8f5ee",
           tamanho=7)
    _caixa(ax, 4.15, 2.55, 2.05, 0.9, "Carga\nconcorrente\n(stress-ng)\nvCPUs 0–3",
           "#fde8e8", tamanho=7)
    _caixa(ax, 1.45, 1.65, 4.75, 0.55, "Isolamento: servidor nas vCPUs 0,1; carga nas 2,3",
           "#ffffff", tamanho=7)

    _caixa(ax, 6.7, 3.0, 2.1, 0.85, "Cliente UDP\nrecebe os quadros\nvCPUs 4,5", "#eee9f8",
           tamanho=7)
    _caixa(ax, 6.7, 1.65, 2.1, 0.85, "Driver e coletores\nmedem servidor e VM\nvCPUs 4,5",
           "#eee9f8", tamanho=7)

    disputa = FancyArrowPatch(
        (3.5, 3.0), (4.15, 3.0), arrowstyle="<->", mutation_scale=10,
        color="#52514e", linewidth=1.0,
    )
    ax.add_patch(disputa)
    ax.text(3.825, 3.12, "disputa", fontsize=5.5, ha="center", color="#52514e")

    ax.text(
        0.5,
        0.38,
        "Frequência, turbo, temperatura e afinidade do processo da VM: "
        "controlados no hospedeiro",
        fontsize=7,
        color="#52514e",
    )
    destino.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destino, format="pdf", bbox_inches="tight", metadata={"CreationDate": None})
    fig.savefig(destino.with_suffix(".png"), format="png", dpi=180, bbox_inches="tight")
    plt.close(fig)
    return destino


def main() -> int:
    config = carregar_yaml(RAIZ / "config" / "experimento.yaml")
    vm = carregar_yaml(RAIZ / "config" / "vm.yaml")
    desenho = resumo_desenho(config, vm)

    dir_tabelas = RAIZ / "article" / "tabelas"
    gerados = [
        gerar_parametros(config, vm, desenho, dir_tabelas / "parametros.tex"),
        tabelas.tabela_desenho(desenho, dir_tabelas / "desenho.tex"),
        tabelas.tabela_ambiente_planejado(vm, dir_tabelas / "ambiente.tex"),
        tabelas.tabela_ambiente_e_desenho(vm, desenho, dir_tabelas / "ambiente-desenho.tex"),
        tabelas.tabela_metricas(dir_tabelas / "metricas.tex"),
        gerar_arquitetura(vm, RAIZ / "article" / "figuras" / "arquitetura.pdf"),
    ]

    print(f"configurações: {desenho['configuracoes']}")
    print(f"execuções: {desenho['execucoes']}")
    print(f"duração estimada: {desenho['duracao_estimada_min']} min")
    for caminho in gerados:
        print(f"gerado: {caminho.relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
