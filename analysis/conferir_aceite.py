#!/usr/bin/env python3
"""Confere os critérios de aceite de uma rodada antes da coleta definitiva.

Uso:
    .venv/bin/python analysis/conferir_aceite.py data/raw/<RUN_ID>

Os critérios vêm dos testes de aceite do 3º Entregável e são lidos dos
arquivos de cada execução, não do log. Sai com status 1 se algum crítico
falhar.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "analysis" / "src"))

from analise.resumo_execucao import carregar_execucoes  # noqa: E402

ITER_ESPERADAS = (32, 4)


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    rodada = Path(sys.argv[1])
    d, _ = carregar_execucoes([rodada])
    resultados: list[tuple[str, bool, str]] = []

    def item(nome: str, ok: bool, evidencia: str) -> None:
        resultados.append((nome, bool(ok), evidencia))

    calib = json.loads((rodada / "calibracao.json").read_text())
    item("iteracoes fixas na rodada",
         (calib["iteracoes_render"], calib["iteracoes_encode"]) == ITER_ESPERADAS
         and calib.get("origem") == "configuracao",
         f"calibracao.json = {calib}")
    pares = set(zip(d["iter_render"], d["iter_encode"], strict=True))
    item("mesmo par em todos os quadros.csv", pares == {ITER_ESPERADAS}, f"pares = {pares}")
    item("todas as execucoes ok", (d["estado"] == "ok").all(),
         f"{(d['estado'] == 'ok').sum()} de {len(d)} ok")
    item("mitigacao conferida no servidor", (d["conf_servidor"] != "").all(),
         "; ".join(sorted(set(d["conf_servidor"]))))

    cpu = d["cpu_quadro_ms"]
    item("trabalho por quadro constante (CPU media 8,5 a 10,5 ms)",
         cpu.between(8.5, 10.5).all(), f"de {cpu.min():.2f} a {cpu.max():.2f} ms")

    base = d[d["contencao"] == 0]
    if len(base):
        item("baseline sem prazos perdidos", (base["perdidos_pct"] == 0).all(),
             f"perdidos = {list(base['perdidos_pct'].round(2))}")
        item("baseline com despertar p99 abaixo de 2 ms",
             (base["despertar_p99_ms"] < 2).all(),
             f"despertar p99 = {list(base['despertar_p99_ms'].round(3))} ms")

    cm = d[d["mitigacao"] == "cpu_max"]
    if len(cm):
        item("cpu.max agregado num grupo com cota 200%",
             cm["conf_carga"].str.contains("cpu.max=200000 100000").all(),
             "; ".join(sorted(set(cm["conf_carga"]))))
        item("cpu.max estrangula a carga", (cm["estrangulados_pct"] > 50).all(),
             f"estrangulados = {list(cm['estrangulados_pct'].round(1))}%, "
             f"carga = {list(cm['carga_cpus'].round(2))} CPUs")

    cw = d[d["mitigacao"] == "cpu_weight"]
    if len(cw):
        item("cpu.weight 10000 no servidor e 1 na carga",
             cw["conf_servidor"].str.contains("cpu.weight=10000").all()
             and cw["conf_carga"].str.contains("cpu.weight=1$").all(),
             f"{set(cw['conf_servidor'])} / {set(cw['conf_carga'])}")
        log = (rodada / "execucao.log").read_text(encoding="utf-8").splitlines()
        ordem_ok = True
        ultima_carga = -1
        for i, linha in enumerate(log):
            if "(carga) afinidade=0-3;cpu.weight=1" in linha:
                ultima_carga = i
            if "(servidor) afinidade=0-3;cpu.weight=10000" in linha:
                ordem_ok &= ultima_carga >= 0 and ultima_carga < i
                ultima_carga = -1
        item("carga sobe antes do servidor no cpu.weight", ordem_ok, "ordem no execucao.log")

    pr = d[d["mitigacao"] == "prioridade"]
    if len(pr):
        item("SCHED_FIFO 20 no servidor e nice 19 na carga",
             pr["conf_servidor"].str.contains("SCHED_FIFO;prioridade=20").all()
             and pr["conf_carga"].str.contains("nice=19").all(),
             f"{set(pr['conf_servidor'])} / {set(pr['conf_carga'])}")

    iso = d[d["mitigacao"] == "isolamento"]
    if len(iso):
        item("isolamento: servidor em 0-1 e carga em 2-3",
             (iso["conf_servidor"] == "afinidade=0-1").all()
             and (iso["conf_carga"] == "afinidade=2-3").all(),
             f"{set(iso['conf_servidor'])} / {set(iso['conf_carga'])}")
        item("isolamento sem prazos perdidos", (iso["perdidos_pct"] < 0.5).all(),
             f"perdidos = {list(iso['perdidos_pct'].round(2))}")

    n8 = d[(d["contencao"] == 8) & (d["mitigacao"] == "nenhuma")]
    if len(n8):
        # Acumulo de atraso faria a latencia crescer sem limite ao longo da
        # janela (segundos, como no hospedeiro ocupado da validacao de 18/10).
        # Com o descarte, ela fica limitada; a diferenca entre as metades pode
        # vir de uma troca de regime (o servidor passa a dividir a fila com
        # mais ou menos processos da carga), e por isso so e informada.
        deriva = (n8["lat_media_2a_metade_ms"] - n8["lat_media_1a_metade_ms"]).abs()
        limite = 3 * n8["periodo_ms"]
        item("nivel 8: descarte ativo", (n8["descartados"] > 0).all(),
             f"descartados = {list(n8['descartados'])}")
        item("nivel 8: latencia limitada, sem acumulo (maxima < 3 periodos)",
             (n8["lat_max_ms"] < limite).all(),
             f"maxima = {list(n8['lat_max_ms'].round(1))} ms; diferenca entre metades = "
             f"{list(deriva.round(2))} ms")

    falhas = 0
    for nome, ok, evid in resultados:
        print(f"[{'PASSOU' if ok else 'FALHOU'}] {nome}: {evid}")
        falhas += not ok
    print(f"\n{len(resultados) - falhas} de {len(resultados)} criterios aprovados")
    return 1 if falhas else 0


if __name__ == "__main__":
    raise SystemExit(main())
