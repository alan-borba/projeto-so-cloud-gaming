#!/usr/bin/env python3
"""Expande o desenho experimental em um plano de execução ordenado.

Lê ``config/experimento.yaml`` e escreve um TSV com uma linha por execução, já
na ordem em que o driver deve rodá-las. Separar esta etapa do driver tem duas
vantagens: o plano pode ser inspecionado e discutido antes de qualquer coleta,
e ele é gravado junto com os dados brutos, virando o registro do que foi de
fato executado.

A ordem é embaralhada com semente fixa. Executar todas as repetições de uma
configuração em sequência confundiria o efeito do tratamento com a deriva
térmica da máquina, que aquece ao longo da rodada; embaralhar distribui essa
deriva entre as configurações. A semente mantém a ordem reproduzível.

Uso:
    expandir_plano.py config/experimento.yaml [--saida plano.tsv] [--resumo]
"""

from __future__ import annotations

import argparse
import itertools
import json
import random
import sys
from pathlib import Path
from typing import Any

import yaml


def carregar(caminho: Path) -> dict[str, Any]:
    with caminho.open(encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    if not isinstance(cfg, dict):
        raise SystemExit(f"{caminho}: raiz do YAML deveria ser um mapeamento")
    for chave in ("fatores", "repeticoes", "workload"):
        if chave not in cfg:
            raise SystemExit(f"{caminho}: chave obrigatória ausente: {chave}")
    return cfg


def combinacoes(fatores: dict[str, list]) -> list[dict[str, Any]]:
    """Produto cartesiano dos níveis, preservando a ordem de declaração."""
    nomes = list(fatores)
    return [dict(zip(nomes, valores, strict=True))
            for valores in itertools.product(*(fatores[n] for n in nomes))]


def excluida(combo: dict[str, Any], regras: list[dict[str, Any]]) -> bool:
    """Uma regra casa quando todos os seus campos casam com a combinação.

    Cada campo aceita um valor único ou uma lista de valores; a lista casa se a
    combinação tiver qualquer um deles. É o suficiente para expressar coisas
    como "contenção 0 só faz sentido sem mitigação".
    """
    for regra in regras or []:
        if all(
            combo.get(campo) in (esperado if isinstance(esperado, list) else [esperado])
            for campo, esperado in regra.items()
        ):
            return True
    return False


def identificador(combo: dict[str, Any]) -> str:
    """Nome de diretório estável e legível para uma configuração."""
    return "__".join(f"{k}-{v}" for k, v in combo.items())


def montar_plano(cfg: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    fatores = cfg["fatores"]
    nomes = list(fatores)
    configs = [c for c in combinacoes(fatores) if not excluida(c, cfg.get("excluir", []))]
    if not configs:
        raise SystemExit("o desenho não sobrou nenhuma configuração após as exclusões")

    repeticoes = int(cfg["repeticoes"])
    execucoes = [
        {**combo, "config_id": identificador(combo), "repeticao": r}
        for combo in configs
        for r in range(1, repeticoes + 1)
    ]

    if cfg.get("aleatorizar", True):
        random.Random(cfg.get("semente", 0)).shuffle(execucoes)

    for i, exec_ in enumerate(execucoes, start=1):
        exec_["ordem"] = i
    return execucoes, nomes


def estimar_duracao(cfg: dict[str, Any], n_execucoes: int) -> float:
    w = cfg.get("workload", {})
    e = cfg.get("execucao", {})
    por_execucao = (
        float(w.get("duracao_s", 60))
        + float(w.get("aquecimento_s", 10))
        + float(e.get("resfriamento_s", 0))
        + 3.0  # margem para subir e derrubar processos e coletores
    )
    return por_execucao * n_execucoes


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("config", type=Path)
    ap.add_argument("--saida", type=Path, help="arquivo TSV (padrão: stdout)")
    ap.add_argument("--resumo", action="store_true",
                    help="imprime um resumo do desenho em JSON na saída de erro")
    args = ap.parse_args()

    cfg = carregar(args.config)
    execucoes, nomes = montar_plano(cfg)

    colunas = ["ordem", "config_id", "repeticao", *nomes]
    linhas = ["\t".join(colunas)]
    linhas += ["\t".join(str(e[c]) for c in colunas) for e in execucoes]
    texto = "\n".join(linhas) + "\n"

    if args.saida:
        args.saida.parent.mkdir(parents=True, exist_ok=True)
        args.saida.write_text(texto, encoding="utf-8")
    else:
        sys.stdout.write(texto)

    if args.resumo:
        n_configs = len({e["config_id"] for e in execucoes})
        segundos = estimar_duracao(cfg, len(execucoes))
        resumo = {
            "projeto": cfg.get("projeto", ""),
            "versao_desenho": cfg.get("versao_desenho"),
            "fatores": {n: cfg["fatores"][n] for n in nomes},
            "configuracoes": n_configs,
            "repeticoes": cfg["repeticoes"],
            "execucoes": len(execucoes),
            "aleatorizado": bool(cfg.get("aleatorizar", True)),
            "semente": cfg.get("semente"),
            "duracao_estimada_min": round(segundos / 60, 1),
        }
        print(json.dumps(resumo, ensure_ascii=False, indent=2), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
