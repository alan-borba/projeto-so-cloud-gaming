"""Geração das tabelas do artigo em LaTeX.

As tabelas saem daqui direto para ``article/tabelas/`` e entram no texto por
``\\input{}``. Nenhum número é digitado à mão no artigo: quando os dados mudam,
basta reexecutar a análise, e o texto acompanha.

O formato usa ``booktabs``, padrão em publicações, com régua superior, régua de
cabeçalho e régua inferior, sem linhas verticais.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from analise import estilo

MS = 1000.0


def _escapar(texto: str) -> str:
    """Neutraliza os caracteres que o LaTeX interpretaria como comando."""
    substituicoes = {
        "\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$",
        "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}",
        "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
    }
    return "".join(substituicoes.get(c, c) for c in str(texto))


def escrever_tabela(df: pd.DataFrame, destino: Path, legenda: str, rotulo_ref: str,
                    alinhamento: str | None = None, nota: str = "") -> Path:
    """Grava um ``table`` completo, pronto para ``\\input{}``."""
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)

    if alinhamento is None:
        alinhamento = "l" + "r" * (len(df.columns) - 1)

    linhas = [
        r"% Gerado por analysis/src/analise/tabelas.py. Nao editar a mao.",
        r"\begin{table}[htb]",
        r"\centering",
        rf"\caption{{{legenda}}}",
        rf"\label{{{rotulo_ref}}}",
        rf"\begin{{tabular}}{{{alinhamento}}}",
        r"\toprule",
        " & ".join(_escapar(c) for c in df.columns) + r" \\",
        r"\midrule",
    ]
    for _, linha in df.iterrows():
        linhas.append(" & ".join(_escapar(v) for v in linha.tolist()) + r" \\")
    linhas += [r"\bottomrule", r"\end{tabular}"]
    if nota:
        linhas.append(rf"\\[2pt]\footnotesize {_escapar(nota)}")
    linhas.append(r"\end{table}")

    destino.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return destino


def _nome_config(contencao, mitigacao) -> str:
    if int(contencao) == 0:
        return "Baseline (sem carga)"
    return f"{estilo.rotulo(str(mitigacao))} ({int(contencao)} conc.)"


def tabela_desempenho(agregado: pd.DataFrame, destino: Path) -> Path:
    """Tempo de quadro por configuração: média, mediana, p95, p99 e IC do p99."""
    linhas = []
    for _, r in agregado.sort_values(["contencao", "mitigacao"]).iterrows():
        linhas.append({
            "Configuração": _nome_config(r["contencao"], r["mitigacao"]),
            "n": int(r.get("repeticoes", 0)),
            "Média (ms)": f"{r.get('media', float('nan')) / MS:.2f}",
            "p50 (ms)": f"{r.get('p50', float('nan')) / MS:.2f}",
            "p95 (ms)": f"{r.get('p95', float('nan')) / MS:.2f}",
            "p99 (ms)": f"{r.get('p99', float('nan')) / MS:.2f}",
            "IC 95\\% do p99 (ms)": (
                f"[{r.get('p99_ic_inf', float('nan')) / MS:.2f};"
                f" {r.get('p99_ic_sup', float('nan')) / MS:.2f}]"
            ),
        })
    return escrever_tabela(
        pd.DataFrame(linhas), destino,
        legenda="Tempo de quadro por configuração. A unidade de análise é a repetição: "
                "cada execução é resumida antes da agregação, e o intervalo de confiança "
                "vem de bootstrap de percentis sobre as repetições.",
        rotulo_ref="tab:desempenho",
        nota="n é o número de repetições. Prazo de quadro a 60 fps: 16,67 ms.",
    )


def tabela_mecanismo(espera: pd.DataFrame, contexto: pd.DataFrame, destino: Path) -> Path:
    """Métricas de mecanismo: espera na runqueue e preempções involuntárias.

    É a tabela que sustenta a explicação. Sem ela o artigo compararia
    configurações; com ela, explica por que elas diferem.
    """
    juntos = espera.merge(contexto, on=["contencao", "mitigacao"],
                          suffixes=("_espera", "_ctx"), how="outer")
    linhas = []
    for _, r in juntos.sort_values(["contencao", "mitigacao"]).iterrows():
        linhas.append({
            "Configuração": _nome_config(r["contencao"], r["mitigacao"]),
            "Espera na runqueue (ms/quadro)": f"{r.get('media_espera', float('nan')) / MS:.3f}",
            "Preempções involuntárias (por quadro)": f"{r.get('media_ctx', float('nan')):.2f}",
        })
    return escrever_tabela(
        pd.DataFrame(linhas), destino,
        legenda="Métricas de mecanismo do escalonador. A espera na fila de execução vem de "
                "\\texttt{/proc/<pid>/schedstat} e as preempções involuntárias de "
                "\\texttt{getrusage}, ambas medidas dentro do próprio laço de quadro.",
        rotulo_ref="tab:mecanismo",
    )


def tabela_ambiente(manifesto: dict, destino: Path) -> Path:
    """Hardware e software da coleta, direto do manifesto do ambiente.

    Preencher esta tabela à mão é como se introduzem erros silenciosos em um
    artigo experimental. Ela sai do JSON gravado na própria rodada.
    """
    cpu = manifesto.get("cpu", {})
    sis = manifesto.get("sistema", {})
    mem = manifesto.get("memoria", {})
    arm = manifesto.get("armazenamento", {})
    sw = manifesto.get("software", {})

    itens = [
        ("Processador", cpu.get("modelo", "?")),
        ("CPUs lógicas", str(cpu.get("logicos", "?"))),
        ("CPUs do experimento", cpu.get("cpus_desempenho_sem_smt", "?")),
        ("Governor de frequência", cpu.get("governor", "?")),
        ("Turbo", "desligado" if str(cpu.get("intel_pstate_no_turbo")) == "1" else "ligado"),
        ("Memória", f"{int(mem.get('total_kb', 0)) / 1048576:.1f} GiB"),
        ("Swap", f"{int(mem.get('swap_total_kb', 0)) / 1048576:.1f} GiB"
                 + (" (zram)" if mem.get("zram") else "")),
        ("Transparent Huge Pages", str(mem.get("transparent_hugepage", "?"))),
        ("Sistema de arquivos", str(arm.get("raiz_fs", "?"))),
        ("Distribuição", sis.get("distro", "?")),
        ("Kernel", sis.get("kernel", "?")),
        ("Virtualização", sis.get("virtualizacao", "?")),
        ("cgroup", f"{sis.get('cgroup', {}).get('tipo', '?')}, controladores: "
                   f"{sis.get('cgroup', {}).get('controladores_delegados', '?')}"),
        ("Compilador", sw.get("gcc", "?")),
        ("Gerador de carga", sw.get("stress_ng", "ausente")),
    ]
    df = pd.DataFrame(itens, columns=["Item", "Valor"])
    return escrever_tabela(
        df, destino,
        legenda="Ambiente de execução dos experimentos, extraído do manifesto gravado "
                "automaticamente no início de cada rodada.",
        rotulo_ref="tab:ambiente", alinhamento="ll",
    )


def tabela_desenho(desenho: dict, destino: Path) -> Path:
    """Resumo do desenho experimental: fatores, níveis e repetições."""
    fatores = desenho.get("fatores", {})
    itens = [("Fator: " + k, ", ".join(str(v) for v in vs)) for k, vs in fatores.items()]
    itens += [
        ("Configurações", str(desenho.get("configuracoes", "?"))),
        ("Repetições por configuração", str(desenho.get("repeticoes", "?"))),
        ("Execuções totais", str(desenho.get("execucoes", "?"))),
        ("Ordem de execução", "aleatorizada" if desenho.get("aleatorizado") else "sequencial"),
        ("Semente da aleatorização", str(desenho.get("semente", "?"))),
    ]
    df = pd.DataFrame(itens, columns=["Item", "Valor"])
    return escrever_tabela(
        df, destino,
        legenda="Desenho experimental. A ordem de execução é sorteada com semente fixa "
                "para que a deriva térmica do hospedeiro não se confunda com o efeito "
                "do tratamento.",
        rotulo_ref="tab:desenho", alinhamento="ll",
    )
