#!/usr/bin/env python3
# ruff: noqa: E501 -- templates Markdown/HTML preservam linhas de tabelas.
"""Gera as fontes do documento separado do 2º Entregável a partir do desenho."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any

import yaml

RAIZ = Path(__file__).resolve().parent.parent
DESTINO = RAIZ / "entregaveis" / "02-projeto-experimental"

ROTULOS = {
    "nenhuma": "sem mitigação",
    "afinidade": "afinidade de CPU",
    "isolamento": "particionamento",
    "cpu_max": "cota (cpu.max)",
    "cpu_weight": "peso (cpu.weight)",
    "prioridade": "prioridade (nice/SCHED_FIFO)",
}


def carregar(caminho: Path) -> dict[str, Any]:
    with caminho.open(encoding="utf-8") as arquivo:
        conteudo = yaml.safe_load(arquivo)
    if not isinstance(conteudo, dict):
        raise SystemExit(f"{caminho}: YAML inválido")
    return conteudo


def valores() -> dict[str, Any]:
    config = carregar(RAIZ / "config" / "experimento.yaml")
    vm = carregar(RAIZ / "config" / "vm.yaml")
    contencao = config["fatores"]["contencao"]
    mitigacoes = config["fatores"]["mitigacao"]
    configuracoes = 1 + (len(contencao) - 1) * len(mitigacoes)
    execucoes = configuracoes * int(config["repeticoes"])
    w = config["workload"]
    e = config["execucao"]
    duracao_min = execucoes * (
        float(w["duracao_s"]) + float(w["aquecimento_s"])
        + float(e["resfriamento_s"]) + 3.0
    ) / 60
    return {
        "config": config,
        "vm": vm,
        "contencao": ", ".join(str(n) for n in contencao),
        "mitigacoes": ", ".join(ROTULOS[m] for m in mitigacoes),
        "configuracoes": configuracoes,
        "execucoes": execucoes,
        "duracao_min": f"{duracao_min:.1f}".replace(".", ","),
        "periodo_ms": f"{1000 / float(w['fps']):.1f}".replace(".", ","),
    }


def gerar_markdown(v: dict[str, Any]) -> str:
    c, vm = v["config"], v["vm"]
    w, e = c["workload"], c["execucao"]
    return f"""<!-- Gerado por analysis/gerar_entregavel2.py. Não editar números à mão. -->
# 2º Entregável — Projeto Experimental

## Contenção de CPU em servidores de Cloud Gaming: impacto na latência de quadro e mitigação por isolamento no Linux

**Integrantes:** Alan Clemente Vieira Borba de Paiva Figueiredo Santos
(202514320027); Thalyson Felicio (202514320009); Carlos Gabriel (202514320024).

### 1. Arquitetura do ambiente experimental

![Arquitetura planejada](../../article/figuras/arquitetura.png)

O experimento será executado em uma VM VirtualBox. Dentro dela, servidor e
carga disputam a partição de CPUs virtuais; cliente, driver e coletores ficam
fora dessa partição. No perfil de isolamento, servidor e carga recebem
subconjuntos disjuntos. Frequência, turbo, temperatura e afinidade da VM são
controlados ou registrados no hospedeiro.

### 2. Hardware e software

| Item | Planejamento |
|---|---|
| Hospedeiro | {vm['hospedeiro']['processador']}; {vm['hospedeiro']['memoria_gib']} GiB; {vm['hospedeiro']['sistema']} |
| Hipervisor | {vm['hospedeiro']['hipervisor']} |
| VM | {vm['vm']['cpus_virtuais']} vCPUs, {vm['vm']['memoria_gib']} GiB, {vm['vm']['disco_gib']} GiB, {vm['vm']['sistema_convidado']} |
| Partição | vCPUs {vm['experimento']['particao_cpus']}; instrumentação nas vCPUs {vm['experimento']['cpus_instrumentacao']} |
| Software | Linux, cgroup v2, gcc, Python, stress-ng e scripts do projeto; versões registradas em manifesto |

### 3. Fatores e configurações que serão comparados

| Fator | Níveis |
|---|---|
| Contenção | {v['contencao']} processos concorrentes |
| Mitigação | {v['mitigacoes']} |

Contenção zero ocorre somente sem mitigação. O desenho contém
**{v['configuracoes']} configurações** e segue *baseline → perturbação → mitigação*.

### 4. Workloads

O servidor sintético em C executa renderização e codificação determinísticas,
envia um pacote UDP por quadro e segue prazos absolutos a {w['fps']} fps
({v['periodo_ms']} ms). O custo alvo é calibrado uma vez sem concorrência e as
mesmas iterações são usadas em toda a rodada. Quadros atrasados avançam até o
próximo período futuro, contabilizando descartes.

A perturbação usa um processo `stress-ng --matrixprod` por unidade de
contenção, confinado à partição. O servidor sintético controla o custo de CPU e
evita depender de GPU dentro da VM.

### 5. Métricas

| Métrica | Papel e origem |
|---|---|
| Latência de quadro (principal) | liberação até fim da codificação/envio; relógio monotônico e folga |
| Tempo de quadro e FPS efetivo | ritmo de entrega e descartes |
| Prazos perdidos | fração cuja latência supera o período |
| Espera na fila e preempções | `/proc/<pid>/schedstat` e `getrusage` |
| Pressão e estrangulamento | PSI e `cpu.stat` |

Serão analisados média, mediana, p95 e p99 da latência por repetição.

### 6. Ferramentas de medição

O `cgserver` usa `clock_gettime`, `schedstat`, `getrusage` e `sched_getcpu`.
O cliente UDP registra entregas e perdas. A cada {c['coleta']['intervalo_s']} s,
o amostrador lê `/proc/stat`, `/proc/pressure/*`, métricas do processo e do
cgroup. Manifestos registram hardware, kernel, virtualização e versões.

### 7. Quantidade de repetições

Serão feitas **{c['repeticoes']} repetições por configuração**, totalizando
**{v['execucoes']} execuções**. Isso permite estimar a variabilidade entre
execuções e realizar comparações não paramétricas, mantendo a rodada executável
em uma noite. A ordem será sorteada com semente {c['semente']} e o aquecimento
de {w['aquecimento_s']} s será descartado.

### 8. Procedimento experimental

1. Preparar o hospedeiro, restringir a VM e verificar o convidado.
2. Gravar o manifesto inicial e calibrar o servidor sem carga.
3. Expandir e sortear o plano.
4. Para cada execução: resfriar por {e['resfriamento_s']} s; iniciar carga,
   cliente, servidor e coletores; conferir a mitigação; descartar o aquecimento;
   medir por {w['duracao_s']} s; encerrar e gravar metadados.
5. Repetir execuções inválidas, gravar o manifesto final, analisar os dados e
   restaurar o hospedeiro.

A duração estimada é **{v['duracao_min']} minutos**. A versão introdutória do
artigo, com Introdução, Fundamentação Teórica e Metodologia Experimental, está
no projeto Overleaf `20262_cbes_so_grupo9_tema_2_1_Carlos_Alan_Thalyson`.
"""


def gerar_html(v: dict[str, Any]) -> str:
    c, vm = v["config"], v["vm"]
    w, e = c["workload"], c["execucao"]
    esc = html.escape
    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><title>2º Entregável</title>
<style>
@page {{ size: A4; margin: 14mm 17mm; }}
* {{ box-sizing: border-box; }}
body {{ font-family: "Times New Roman", serif; font-size: 10.5pt;
  line-height: 1.16; color: #111; margin: 0; text-align: justify; }}
h1 {{ font-size: 16pt; text-align: center; margin: 0 0 2mm; }}
.subtitulo {{ font-size: 13pt; font-weight: bold; text-align: center; margin: 0 0 2mm; }}
.integrantes {{ font-size: 9pt; text-align: center; margin: 0 0 4mm; }}
h2 {{ font-size: 11.5pt; margin: 3mm 0 1mm; page-break-after: avoid; }}
p {{ margin: 0 0 1.5mm; }}
table {{ border-collapse: collapse; width: 100%; margin: 1.5mm 0 2mm;
  font-size: 9pt; page-break-inside: avoid; }}
th, td {{ border-bottom: 0.3pt solid #777; padding: 1mm 1.3mm; vertical-align: top; }}
th {{ text-align: left; border-top: 0.7pt solid #222; font-weight: bold; }}
figure {{ margin: 1mm auto 2mm; text-align: center; page-break-inside: avoid; }}
figure img {{ width: 82%; max-height: 67mm; object-fit: contain; }}
figcaption {{ font-size: 8.5pt; font-weight: bold; margin-top: 1mm; }}
ol {{ margin: 1mm 0 2mm 5mm; padding-left: 4mm; }} li {{ margin-bottom: .7mm; }}
code {{ font-family: "Courier New", monospace; font-size: 8.5pt; }}
.fecho {{ margin-top: 2mm; font-style: italic; }}
</style></head><body>
<h1>2º Entregável — Projeto Experimental</h1>
<div class="subtitulo">Contenção de CPU em servidores de Cloud Gaming:<br>
impacto na latência de quadro e mitigação por isolamento no Linux</div>
<div class="integrantes"><b>Integrantes:</b> Alan Clemente Vieira Borba de Paiva
Figueiredo Santos (202514320027); Thalyson Felicio (202514320009); Carlos Gabriel
(202514320024).</div>

<h2>1. Arquitetura do ambiente experimental</h2>
<figure><img src="../../article/figuras/arquitetura.png"
alt="Arquitetura planejada"><figcaption>Figura 1 — Arquitetura planejada.</figcaption></figure>
<p>O experimento será executado em uma VM VirtualBox. Servidor e carga disputam
a partição de CPUs virtuais; cliente, driver e coletores ficam fora dela. No
isolamento, servidor e carga recebem subconjuntos disjuntos. Frequência, turbo,
temperatura e afinidade da VM são controlados ou registrados no hospedeiro.</p>

<h2>2. Hardware e software</h2>
<table><tr><th>Item</th><th>Planejamento</th></tr>
<tr><td>Hospedeiro</td><td>{esc(vm['hospedeiro']['processador'])};
{vm['hospedeiro']['memoria_gib']} GiB; {esc(vm['hospedeiro']['sistema'])}</td></tr>
<tr><td>Hipervisor</td><td>{esc(vm['hospedeiro']['hipervisor'])}</td></tr>
<tr><td>VM</td><td>{vm['vm']['cpus_virtuais']} vCPUs,
{vm['vm']['memoria_gib']} GiB, {vm['vm']['disco_gib']} GiB;
{esc(vm['vm']['sistema_convidado'])}</td></tr>
<tr><td>Partição</td><td>vCPUs {esc(vm['experimento']['particao_cpus'])};
instrumentação nas vCPUs {esc(vm['experimento']['cpus_instrumentacao'])}</td></tr>
<tr><td>Software</td><td>Linux, cgroup v2, gcc, Python, stress-ng e scripts;
versões registradas em manifesto.</td></tr></table>

<h2>3. Fatores e configurações que serão comparados</h2>
<table><tr><th>Fator</th><th>Níveis</th></tr>
<tr><td>Contenção</td><td>{v['contencao']} processos concorrentes</td></tr>
<tr><td>Mitigação</td><td>{esc(v['mitigacoes'])}</td></tr></table>
<p>Contenção zero ocorre somente sem mitigação. São <b>{v['configuracoes']}
configurações</b> no encadeamento <i>baseline → perturbação → mitigação</i>.</p>

<h2>4. Workloads (cargas de trabalho)</h2>
<p>O servidor sintético em C executa renderização e codificação determinísticas,
envia UDP e segue prazos absolutos a {w['fps']} fps ({v['periodo_ms']} ms). O
custo é calibrado uma vez sem concorrência e as mesmas iterações são usadas na
rodada. Quadros atrasados avançam ao próximo período futuro e geram descartes.</p>
<p>A perturbação usa um processo <code>stress-ng --matrixprod</code> por unidade
de contenção, confinado à partição. O modelo controla o custo e dispensa GPU.</p>

<h2>5. Métricas</h2>
<table><tr><th>Métrica</th><th>Papel e origem</th></tr>
<tr><td>Latência de quadro</td><td>Principal: liberação até fim da codificação/envio</td></tr>
<tr><td>Tempo de quadro, FPS e prazos</td><td>Ritmo, descartes e fração acima do período</td></tr>
<tr><td>Espera e preempções</td><td><code>schedstat</code> e <code>getrusage</code></td></tr>
<tr><td>Pressão e estrangulamento</td><td>PSI e <code>cpu.stat</code></td></tr></table>
<p>Serão analisados média, mediana, p95 e p99 da latência por repetição.</p>

<h2>6. Ferramentas de medição</h2>
<p>O servidor usa <code>clock_gettime</code>, <code>schedstat</code>,
<code>getrusage</code> e <code>sched_getcpu</code>. O cliente UDP registra
entregas e perdas. A cada {c['coleta']['intervalo_s']} s, o amostrador lê
<code>/proc/stat</code>, <code>/proc/pressure/*</code>, processo e cgroup.
Manifestos registram hardware, kernel, virtualização e versões.</p>

<h2>7. Quantidade de repetições</h2>
<p>Serão feitas <b>{c['repeticoes']} repetições por configuração</b>, totalizando
<b>{v['execucoes']} execuções</b>. Isso permite estimar a variabilidade e fazer
comparações não paramétricas, mantendo a rodada executável em uma noite. A
ordem é sorteada com semente {c['semente']}; {w['aquecimento_s']} s de
aquecimento são descartados.</p>

<h2>8. Procedimento experimental</h2>
<ol><li>Preparar o hospedeiro, restringir a VM e verificar o convidado.</li>
<li>Gravar manifesto inicial e calibrar o servidor sem carga.</li>
<li>Expandir e sortear o plano.</li>
<li>Para cada execução: resfriar por {e['resfriamento_s']} s; iniciar carga,
cliente, servidor e coletores; conferir a mitigação; descartar o aquecimento;
medir por {w['duracao_s']} s; encerrar e gravar metadados.</li>
<li>Repetir execuções inválidas, gravar o manifesto final, analisar os dados e
restaurar o hospedeiro.</li></ol>
<p>A duração estimada é <b>{v['duracao_min']} minutos</b>.</p>
<p class="fecho">A versão introdutória do artigo, com Introdução, Fundamentação
Teórica e Metodologia Experimental, está no projeto Overleaf
<code>20262_cbes_so_grupo9_tema_2_1_Carlos_Alan_Thalyson</code>.</p>
</body></html>
"""


def escrever(caminho: Path, conteudo: str) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with caminho.open("w", encoding="utf-8", newline="\n") as arquivo:
        arquivo.write(conteudo)


def main() -> int:
    v = valores()
    escrever(DESTINO / "entregavel2.md", gerar_markdown(v))
    escrever(DESTINO / "entregavel2.html", gerar_html(v))
    print(f"gerado: {DESTINO.relative_to(RAIZ) / 'entregavel2.md'}")
    print(f"gerado: {DESTINO.relative_to(RAIZ) / 'entregavel2.html'}")
    print(f"configurações={v['configuracoes']} execuções={v['execucoes']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
