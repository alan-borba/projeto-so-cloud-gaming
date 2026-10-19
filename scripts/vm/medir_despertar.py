#!/usr/bin/env python3
"""Mede, dentro da VM, o atraso com que um processo acorda de um sono curto.

Uso (no convidado):
    python3 scripts/vm/medir_despertar.py [--cpus 0,1,2,3] [--duracao 5]
                                          [--periodo-ms 10] [--limite-p99-ms 2]

Por que isto existe. Na madrugada de 19/10 o piloto rodou numa sessão do
VirtualBox em que os timers do convidado chegavam com dezenas a centenas de
milissegundos de atraso, mesmo sem carga nenhuma. O servidor acordava tarde,
perdia o prazo e descartava quadros, e nenhuma métrica do convidado acusava:
sem tempo roubado, sem espera na fila, sem pressão de CPU. O defeito é da
sessão do VirtualBox (some ao desligar e religar a VM, e às vezes volta na
religação seguinte), então precisa ser conferido antes de cada coleta.

Para cada CPU pedida, um processo filho fixado nela dorme até o próximo
múltiplo de --periodo-ms, como o laço do cgserver, e registra quanto acordou
depois do alvo. Sai com status 1 se o p99 de alguma CPU passar do limite.
"""

from __future__ import annotations

import argparse
import os
import sys
import time


def medir(cpu: int, duracao: float, periodo: float) -> list[float]:
    os.sched_setaffinity(0, {cpu})
    atrasos = []
    inicio = time.monotonic()
    alvo = inicio
    while time.monotonic() - inicio < duracao:
        alvo += periodo
        espera = alvo - time.monotonic()
        if espera > 0:
            time.sleep(espera)
        atraso = time.monotonic() - alvo
        atrasos.append(atraso * 1000)
        # Como o cgserver, reancora na grade em vez de tentar recuperar.
        if atraso > periodo:
            alvo = time.monotonic()
    return atrasos


def percentil(v: list[float], p: float) -> float:
    v = sorted(v)
    return v[min(len(v) - 1, round(p / 100 * (len(v) - 1)))]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cpus", default="0,1,2,3",
                    help="CPUs do convidado a testar (padrão: a partição)")
    ap.add_argument("--duracao", type=float, default=5.0, help="segundos por CPU")
    ap.add_argument("--periodo-ms", type=float, default=10.0)
    ap.add_argument("--limite-p99-ms", type=float, default=2.0)
    args = ap.parse_args()

    reprovou = False
    print("cpu,despertares,p50_ms,p90_ms,p99_ms,max_ms,acima_2ms_pct")
    for cpu in (int(c) for c in args.cpus.split(",")):
        leitura, escrita = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(leitura)
            a = medir(cpu, args.duracao, args.periodo_ms / 1000)
            os.write(escrita, ",".join(f"{x:.4f}" for x in a).encode())
            os._exit(0)
        os.close(escrita)
        dados = b""
        while bloco := os.read(leitura, 65536):
            dados += bloco
        os.waitpid(pid, 0)
        a = [float(x) for x in dados.decode().split(",") if x]
        p99 = percentil(a, 99)
        reprovou |= p99 > args.limite_p99_ms
        acima = 100 * sum(1 for x in a if x > 2) / len(a)
        print(f"{cpu},{len(a)},{percentil(a, 50):.3f},{percentil(a, 90):.3f},"
              f"{p99:.3f},{max(a):.3f},{acima:.1f}")
    if reprovou:
        print(f"REPROVADO: p99 acima de {args.limite_p99_ms} ms; desligue e religue a VM "
              "(scripts/vm/vm.sh parar && scripts/vm/vm.sh iniciar) e meça de novo",
              file=sys.stderr)
        return 1
    print(f"aprovado: p99 abaixo de {args.limite_p99_ms} ms em todas as CPUs", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
