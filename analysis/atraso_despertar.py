#!/usr/bin/env python3
"""Separa o atraso de cada quadro em despertar tardio, espera na fila e trabalho.

Uso:
    python3 analysis/atraso_despertar.py DIR_DA_RODADA

Grava ``despertar-por-execucao.csv`` e ``despertar-por-configuracao.csv`` no
diretório da rodada e imprime a tabela por configuração.

Por que isto existe. A latência de quadro do cgserver mistura três coisas: o
quanto o servidor acordou depois do início do slot, o quanto esperou na fila
e o quanto durou o trabalho. Sob contenção real, o atraso vem da fila. Numa
sessão ruim do VirtualBox, vem do despertar, sem fila nenhuma, e a
comparação entre mitigações deixa de medir o escalonador do convidado.

Definições (por quadro medido, fora do aquecimento):

- despertar  = t_inicio_us - seq * periodo_us (início real menos início do slot);
- trabalho   = trabalho_us (render + encode, tempo de parede);
- espera     = espera_runqueue_us acumulada desde o quadro anterior;
- slots      = quadros medidos + descartados; um quadro descartado é um slot
  que o jogador não recebeu, e por isso entra no denominador da entrega.
"""

from __future__ import annotations

import csv
import io
import json
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path


def ler_quadros(arq: Path) -> tuple[dict[str, str], list[dict[str, str]]]:
    meta, corpo = {}, []
    for linha in arq.read_text(encoding="utf-8").splitlines():
        if linha.startswith("#"):
            chave, _, valor = linha[1:].strip().partition("=")
            meta[chave] = valor
        else:
            corpo.append(linha)
    return meta, list(csv.DictReader(io.StringIO("\n".join(corpo))))


def percentil(v: list[float], p: float) -> float:
    v = sorted(v)
    return v[min(len(v) - 1, round(p / 100 * (len(v) - 1)))]


def resumir(rep: Path) -> dict | None:
    arq = rep / "quadros.csv"
    if not arq.exists():
        return None
    meta, linhas = ler_quadros(arq)
    med = [r for r in linhas if r["aquecimento"] == "0"]
    if not med:
        return None
    periodo = float(meta["periodo_us"])
    desp = [(int(r["t_inicio_us"]) - int(r["seq"]) * periodo) / 1000 for r in med]
    trab = [int(r["trabalho_us"]) / 1000 for r in med]
    esp = [int(r["espera_runqueue_us"]) / 1000 for r in med]
    descartados = sum(int(r["descartados"]) for r in med)
    no_prazo = sum(1 for r in med if r["perdeu_prazo"] == "0")
    slots = len(med) + descartados
    arq_exec = rep / "execucao.json"
    execucao = json.loads(arq_exec.read_text()) if arq_exec.exists() else {}
    fatores = execucao.get("fatores", {})
    return {
        "config_id": rep.parent.name,
        "contencao": fatores.get("contencao", ""),
        "mitigacao": fatores.get("mitigacao", ""),
        "repeticao": rep.name.removeprefix("rep"),
        "ordem": execucao.get("ordem", ""),
        "quadros_medidos": len(med),
        "descartados": descartados,
        "slots": slots,
        "entregues_no_prazo_pct": round(100 * no_prazo / slots, 2),
        "despertar_p50_ms": round(percentil(desp, 50), 3),
        "despertar_p99_ms": round(percentil(desp, 99), 3),
        "despertar_acima_2ms_pct": round(100 * sum(1 for d in desp if d > 2) / len(desp), 2),
        "espera_p99_ms": round(percentil(esp, 99), 3),
        "trabalho_p50_ms": round(percentil(trab, 50), 3),
        "trabalho_p99_ms": round(percentil(trab, 99), 3),
        "cpu_media_ms": round(st.mean(int(r["exec_cpu_us"]) for r in med) / 1000, 3),
    }


def escrever(destino: Path, linhas: list[dict]) -> None:
    with destino.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(linhas)


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    rodada = Path(sys.argv[1])
    execucoes = [r for r in (resumir(p) for p in sorted(rodada.glob("*/rep*"))) if r]
    if not execucoes:
        print(f"nenhum quadros.csv em {rodada}", file=sys.stderr)
        return 1
    escrever(rodada / "despertar-por-execucao.csv", execucoes)

    grupos: dict[str, list[dict]] = defaultdict(list)
    for e in execucoes:
        grupos[e["config_id"]].append(e)
    medias = ["entregues_no_prazo_pct", "despertar_p50_ms", "despertar_p99_ms",
              "despertar_acima_2ms_pct", "espera_p99_ms", "trabalho_p50_ms",
              "trabalho_p99_ms", "cpu_media_ms"]
    por_config = []
    def ordem(kv):
        return (int(kv[1][0]["contencao"] or 0), kv[0])

    for config_id, reps in sorted(grupos.items(), key=ordem):
        linha = {"config_id": config_id, "contencao": reps[0]["contencao"],
                 "mitigacao": reps[0]["mitigacao"], "repeticoes": len(reps)}
        for m in medias:
            linha[m] = round(st.mean(r[m] for r in reps), 3)
        linha["entregues_no_prazo_min_pct"] = min(r["entregues_no_prazo_pct"] for r in reps)
        por_config.append(linha)
    escrever(rodada / "despertar-por-configuracao.csv", por_config)

    print(f"{'configuração':40s} {'entregue%':>9s} {'desp p50':>8s} {'desp p99':>8s} {'>2ms%':>6s} "
          f"{'fila p99':>8s} {'trab p99':>8s}")
    for c in por_config:
        print(f"{c['config_id']:40s} {c['entregues_no_prazo_pct']:9.1f} "
              f"{c['despertar_p50_ms']:8.2f} {c['despertar_p99_ms']:8.2f} "
              f"{c['despertar_acima_2ms_pct']:6.1f} {c['espera_p99_ms']:8.2f} "
              f"{c['trabalho_p99_ms']:8.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
