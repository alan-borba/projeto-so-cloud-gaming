"""Resumo de uma execução (uma repetição), a unidade de análise do artigo.

Cada execução vira uma linha com as métricas de desempenho, de mecanismo e
de sentinela. A agregação entre repetições e os testes ficam em
``analise.inferencia``; aqui nada é comparado.

Definições, por quadro medido (fora do aquecimento):

- latência  = período − folga: da liberação do quadro ao fim da codificação e
  do envio;
- prazo perdido: latência acima do período (16,7 ms a 60 fps);
- entrega no prazo = quadros no prazo / (quadros medidos + descartados). Um
  período descartado é um quadro que o jogador não recebeu, por isso entra no
  denominador. Os percentis de latência, ao contrário, só existem para os
  quadros produzidos;
- despertar = início real do quadro − início do período, medido só nos quadros
  em que o servidor de fato dormiu: o quadro anterior terminou no prazo, não
  houve período pulado entre os dois e não houve espera na fila. Assim o
  atraso herdado de um quadro estourado e a espera por CPU ficam de fora, e o
  que sobra é o atraso do timer, que é o que denuncia uma sessão ruim do
  VirtualBox;
- CPU por quadro = média de ``exec_cpu_us``; a soma do kernel é serrilhada
  quadro a quadro, mas a média por execução é estável.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .carregar import ler_csv_com_cabecalho

# cpu_max_10ms (teste complementar do 5o Entregavel) fica no fim, para nao
# mudar a ordem nem as cores das mitigacoes da coleta definitiva.
ORDEM_MITIGACAO = ["nenhuma", "afinidade", "isolamento", "cpu_max", "cpu_weight", "prioridade",
                   "cpu_max_10ms"]

# Sentinela de interferência do hospedeiro, fixado antes da coleta definitiva.
LIMITE_DESPERTAR_P99_MS = 2.0
TOLERANCIA_CPU_QUADRO = 0.10
MINIMO_QUADROS_DESPERTAR = 100


def _cgroup(rep: Path) -> dict:
    arq = rep / "cgroup.csv"
    if not arq.exists():
        return {}
    dados, _ = ler_csv_com_cabecalho(arq)
    if len(dados) < 2:
        return {}
    # O amostrador grava o incremento de cada intervalo; a primeira linha não
    # tem intervalo anterior.
    dt = float(dados["t_rel_s"].iloc[-1] - dados["t_rel_s"].iloc[0])
    uso = float(dados["usage_us"].iloc[1:].sum()) / 1e6
    per = float(dados["periodos"].iloc[1:].sum())
    est = float(dados["estrangulamentos"].iloc[1:].sum())
    return {
        "carga_cpus": uso / dt if dt > 0 else np.nan,
        "carga_periodos": per,
        "estrangulados_pct": 100.0 * est / per if per > 0 else np.nan,
        "estrangulado_ms_por_s": (float(dados["estrangulado_us"].iloc[1:].sum()) / 1e3 / dt
                                  if dt > 0 else np.nan),
    }


def quadros_medidos(rep: Path) -> tuple[pd.DataFrame, dict[str, str]]:
    """Quadros fora do aquecimento, com latência e despertar em ms."""
    quadros, meta = ler_csv_com_cabecalho(rep / "quadros.csv")
    periodo = float(meta["periodo_us"])
    q = quadros.copy()
    q["latencia_ms"] = (periodo - q["folga_us"]) / 1000.0
    q["atraso_inicio_ms"] = (q["t_inicio_us"] - q["seq"] * periodo) / 1000.0
    anterior_no_prazo = q["folga_us"].shift(1) >= 0
    consecutivo = q["seq"].diff() == 1
    sem_fila = q["espera_runqueue_us"] <= 100
    q["dormiu"] = anterior_no_prazo & consecutivo & sem_fila
    med = q[q["aquecimento"] == 0].reset_index(drop=True)
    return med, meta


def resumir_execucao(rep: Path) -> tuple[dict, pd.DataFrame]:
    """Linha de resumo e quadros medidos de uma repetição."""
    execucao = json.loads((rep / "execucao.json").read_text(encoding="utf-8"))
    fat = execucao["fatores"]
    linha: dict = {
        "rodada": rep.parent.parent.name,
        "config_id": execucao["config_id"],
        "contencao": int(fat["contencao"]),
        "mitigacao": fat["mitigacao"],
        "repeticao": int(execucao["repeticao"]),
        "ordem": int(execucao.get("ordem", 0)),
        "estado": execucao["resultado"]["estado"],
        "observacao": execucao["resultado"].get("observacao", ""),
        "conf_servidor": execucao.get("mitigacao_conferida", {}).get("servidor", ""),
        "conf_carga": execucao.get("mitigacao_conferida", {}).get("carga", ""),
    }
    if not (rep / "quadros.csv").exists():
        return linha, pd.DataFrame()

    med, meta = quadros_medidos(rep)
    periodo_ms = float(meta["periodo_us"]) / 1000.0
    descartados = int(med["descartados"].sum())
    slots = len(med) + descartados
    no_prazo = int((med["perdeu_prazo"] == 0).sum())
    lat = med["latencia_ms"].to_numpy()
    metade = len(med) // 2
    dormiu = med.loc[med["dormiu"], "atraso_inicio_ms"].to_numpy()
    cpus = med["cpu"].value_counts(normalize=True)

    linha.update({
        "periodo_ms": periodo_ms,
        "iter_render": int(meta["iteracoes_render"]),
        "iter_encode": int(meta["iteracoes_encode"]),
        "quadros": len(med),
        "descartados": descartados,
        "slots": slots,
        "lat_media_ms": float(np.mean(lat)),
        "lat_mediana_ms": float(np.median(lat)),
        "lat_p95_ms": float(np.percentile(lat, 95)),
        "lat_p99_ms": float(np.percentile(lat, 99)),
        "lat_max_ms": float(np.max(lat)),
        "lat_media_1a_metade_ms": float(np.mean(lat[:metade])),
        "lat_media_2a_metade_ms": float(np.mean(lat[metade:])),
        "perdidos_pct": 100.0 * float(med["perdeu_prazo"].mean()),
        "entregues_no_prazo_pct": 100.0 * no_prazo / slots if slots else np.nan,
        "fps_efetivo": len(med) / (slots * periodo_ms / 1000.0) if slots else np.nan,
        "espera_ms": float(med["espera_runqueue_us"].mean()) / 1000.0,
        "espera_p99_ms": float(np.percentile(med["espera_runqueue_us"], 99)) / 1000.0,
        "preempcoes": float(med["ctx_involuntario"].mean()),
        "trocas_voluntarias": float(med["ctx_voluntario"].mean()),
        "trabalho_ms": float(med["trabalho_us"].mean()) / 1000.0,
        "cpu_quadro_ms": float(med["exec_cpu_us"].mean()) / 1000.0,
        "despertar_n": int(len(dormiu)),
        "despertar_p50_ms": float(np.median(dormiu)) if len(dormiu) else np.nan,
        "despertar_p99_ms": (float(np.percentile(dormiu, 99))
                             if len(dormiu) >= MINIMO_QUADROS_DESPERTAR else np.nan),
        "cpu_modal": int(cpus.index[0]),
        "cpu_modal_frac": float(cpus.iloc[0]),
        "cpus_distintas": int(len(cpus)),
    })
    linha.update(_cgroup(rep))
    med = med.assign(contencao=linha["contencao"], mitigacao=linha["mitigacao"],
                     repeticao=linha["repeticao"], rodada=linha["rodada"])
    return linha, med


def carregar_execucoes(rodadas: list[Path]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Resume todas as execuções de uma ou mais rodadas.

    Quando a mesma configuração e repetição aparece em mais de uma rodada
    (uma rodada complementar), vale a execução ``ok`` mais recente.
    """
    linhas, quadros = [], []
    for rodada in rodadas:
        for rep in sorted(Path(rodada).glob("contencao-*/rep*")):
            if not (rep / "execucao.json").exists():
                continue
            linha, med = resumir_execucao(rep)
            linhas.append(linha)
            if not med.empty:
                quadros.append(med[["rodada", "contencao", "mitigacao", "repeticao", "seq",
                                    "t_inicio_us", "latencia_ms", "perdeu_prazo", "cpu",
                                    "espera_runqueue_us"]])
    por_exec = pd.DataFrame(linhas)
    if por_exec.empty:
        return por_exec, pd.DataFrame()
    por_exec = (por_exec.sort_values(["rodada"])
                .assign(_ok=lambda d: d["estado"] == "ok")
                .sort_values(["_ok", "rodada"])
                .drop_duplicates(["contencao", "mitigacao", "repeticao"], keep="last")
                .drop(columns="_ok"))
    por_exec["ordem_mit"] = por_exec["mitigacao"].map(ORDEM_MITIGACAO.index)
    por_exec = por_exec.sort_values(["contencao", "ordem_mit", "repeticao"]).reset_index(drop=True)
    q = pd.concat(quadros, ignore_index=True) if quadros else pd.DataFrame()
    if not q.empty:
        chaves = por_exec[["rodada", "contencao", "mitigacao", "repeticao"]]
        q = q.merge(chaves, on=["rodada", "contencao", "mitigacao", "repeticao"])
    return por_exec, q


def marcar_sentinela(por_exec: pd.DataFrame) -> pd.DataFrame:
    """Sinaliza execuções com indício de interferência do hospedeiro.

    Critério fixado antes da coleta: despertar com p99 acima de 2 ms, ou CPU
    média por quadro fora de ±10% da mediana do baseline.
    """
    d = por_exec.copy()
    base = d[(d["contencao"] == 0) & (d["estado"] == "ok")]["cpu_quadro_ms"]
    ref = float(base.median()) if len(base) else np.nan
    d["cpu_quadro_ref_ms"] = ref
    d["sinal_despertar"] = d["despertar_p99_ms"] > LIMITE_DESPERTAR_P99_MS
    d["sinal_cpu"] = (d["cpu_quadro_ms"] - ref).abs() > TOLERANCIA_CPU_QUADRO * ref
    d["sinalizada"] = d["sinal_despertar"].fillna(False) | d["sinal_cpu"].fillna(False)
    return d
