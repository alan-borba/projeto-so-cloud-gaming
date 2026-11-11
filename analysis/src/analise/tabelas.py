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


def _numero(valor: float, casas: int = 2) -> str:
    """Formata número para texto científico em português."""
    return f"{valor:.{casas}f}".replace(".", ",")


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
        r"\footnotesize",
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

    with destino.open("w", encoding="utf-8", newline="\n") as arquivo:
        arquivo.write("\n".join(linhas) + "\n")
    return destino


def _nome_config(contencao, mitigacao) -> str:
    if int(contencao) == 0:
        return "Baseline (sem carga)"
    return f"{estilo.rotulo(str(mitigacao))} ({int(contencao)} conc.)"


def tabela_desempenho(agregado: pd.DataFrame, destino: Path) -> Path:
    """Latência por configuração: média, mediana, p95, p99 e IC do p99."""
    linhas = []
    for _, r in agregado.sort_values(["contencao", "mitigacao"]).iterrows():
        linhas.append({
            "Configuração": _nome_config(r["contencao"], r["mitigacao"]),
            "n": int(r.get("repeticoes", 0)),
            "Média (ms)": _numero(r.get("media", float("nan")) / MS),
            "p50 (ms)": _numero(r.get("p50", float("nan")) / MS),
            "p95 (ms)": _numero(r.get("p95", float("nan")) / MS),
            "p99 (ms)": _numero(r.get("p99", float("nan")) / MS),
            "IC 95% do p99 (ms)": (
                f"[{_numero(r.get('p99_ic_inf', float('nan')) / MS)}; "
                f"{_numero(r.get('p99_ic_sup', float('nan')) / MS)}]"
            ),
        })
    return escrever_tabela(
        pd.DataFrame(linhas), destino,
        legenda="Latência de quadro por configuração. A unidade de análise é a repetição: "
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
            "Espera na runqueue (ms/quadro)": _numero(
                r.get("media_espera", float("nan")) / MS, 3
            ),
            "Preempções involuntárias (por quadro)": _numero(
                r.get("media_ctx", float("nan")), 2
            ),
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
        ("CPUs do experimento", manifesto.get("experimento", {}).get(
            "particao_cpus", cpu.get("cpus_desempenho_sem_smt", "?"))),
        ("Governor de frequência", cpu.get("governor", "?")),
        ("Turbo", "desligado" if str(cpu.get("intel_pstate_no_turbo")) == "1" else "ligado"),
        ("Memória", f"{_numero(int(mem.get('total_kb', 0)) / 1048576, 1)} GiB"),
        ("Swap", f"{_numero(int(mem.get('swap_total_kb', 0)) / 1048576, 1)} GiB"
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


LEGENDA_DESENHO = ("Desenho experimental. A ordem de execução é sorteada com semente fixa "
                   "para que a deriva térmica do hospedeiro não se confunda com o efeito "
                   "do tratamento.")
LEGENDA_AMBIENTE = ("Ambiente da coleta definitiva. Os valores observados em cada rodada "
                    "ficam nos manifestos e nos registros do hospedeiro.")


def tabela_desenho(desenho: dict, destino: Path) -> Path:
    """Resumo do desenho experimental: fatores, níveis e repetições."""
    return escrever_tabela(
        _df_desenho(desenho), destino,
        legenda=LEGENDA_DESENHO,
        rotulo_ref="tab:desenho",
        alinhamento=r">{\raggedright\arraybackslash}p{4.1cm}"
                    r">{\raggedright\arraybackslash}p{8.1cm}",
    )


def _df_desenho(desenho: dict) -> pd.DataFrame:
    fatores = desenho.get("fatores", {})
    rotulos_fatores = {"contencao": "Contenção", "mitigacao": "Mitigação"}
    itens = [
        ("Fator: " + rotulos_fatores.get(k, k), ", ".join(
            estilo.rotulo(str(v)) if k == "mitigacao" else str(v) for v in vs
        ))
        for k, vs in fatores.items()
    ]
    itens += [
        ("Configurações", str(desenho.get("configuracoes", "?"))),
        ("Repetições por configuração", str(desenho.get("repeticoes", "?"))),
        ("Execuções totais", str(desenho.get("execucoes", "?"))),
        ("Ordem de execução", "aleatorizada" if desenho.get("aleatorizado") else "sequencial"),
        ("Semente da aleatorização", str(desenho.get("semente", "?"))),
    ]
    extras = desenho.get("planejamento", {})
    itens += [
        ("Janela medida", f"{extras.get('duracao_s', '?')} s"),
        ("Aquecimento descartado", f"{extras.get('aquecimento_s', '?')} s"),
        ("Resfriamento entre execuções", f"{extras.get('resfriamento_s', '?')} s"),
        ("Taxa de quadros", f"{extras.get('fps', '?')} fps"),
        ("Custo alvo de CPU por quadro",
         f"{str(extras.get('trabalho_ms', '?')).replace('.', ',')} ms"),
        ("Iterações por quadro (renderização/codificação)",
         str(extras.get("iteracoes", "?"))),
        ("Partição experimental", str(extras.get("particao_cpus", "?"))),
        (
            "Duração estimada",
            f"{str(desenho.get('duracao_estimada_min', '?')).replace('.', ',')} min",
        ),
    ]
    return pd.DataFrame(itens, columns=["Item", "Valor"])


def tabela_ambiente_planejado(vm: dict, destino: Path) -> Path:
    """Ambiente da coleta definitiva."""
    return escrever_tabela(
        _df_ambiente(vm), destino,
        legenda=LEGENDA_AMBIENTE,
        rotulo_ref="tab:ambiente",
        alinhamento=r">{\raggedright\arraybackslash}p{3.5cm}"
                    r">{\raggedright\arraybackslash}p{8.7cm}",
    )


def _df_ambiente(vm: dict) -> pd.DataFrame:
    host = vm["hospedeiro"]
    convidado = vm["vm"]
    experimento = vm["experimento"]
    itens = [
        ("Hospedeiro", host["processador"]),
        ("Memória do hospedeiro", f"{host['memoria_gib']} GiB"),
        ("Sistema do hospedeiro", f"{host['sistema']}, kernel {host['kernel_referencia']}"),
        ("Hipervisor", host["hipervisor"]),
        ("CPUs do hospedeiro usadas pela VM", host.get("cpus_vm", "--")),
        ("Sistema convidado", f"{convidado['sistema_convidado']}"
         + (f", kernel {convidado['kernel']}" if convidado.get("kernel") else "")),
        ("Recursos da VM", f"{convidado['cpus_virtuais']} vCPUs, "
         f"{convidado['memoria_gib']} GiB de memória, {convidado['disco_gib']} GiB de disco"),
        ("Partição experimental", experimento["particao_cpus"]),
        ("Instrumentação", f"vCPUs {experimento['cpus_instrumentacao']}, fora da partição"),
    ]
    return pd.DataFrame(itens, columns=["Item", "Valor"])


def tabela_ambiente_e_desenho(vm: dict, desenho: dict, destino: Path) -> Path:
    """Ambiente e desenho lado a lado, num único float, para economizar página."""
    def bloco(df: pd.DataFrame, legenda: str, rotulo: str, colunas: str) -> list[str]:
        li = [r"\begin{minipage}[t]{0.485\textwidth}", r"\centering",
              rf"\caption{{{legenda}}}", rf"\label{{{rotulo}}}",
              rf"\begin{{tabular}}{{{colunas}}}", r"\toprule",
              " & ".join(_escapar(c) for c in df.columns) + r" \\", r"\midrule"]
        for _, linha in df.iterrows():
            li.append(" & ".join(_escapar(v) for v in linha.tolist()) + r" \\")
        li += [r"\bottomrule", r"\end{tabular}", r"\end{minipage}"]
        return li

    col = r">{\raggedright\arraybackslash}p{2.1cm}>{\raggedright\arraybackslash}p{4.3cm}"
    linhas = [r"% Gerado por analysis/src/analise/tabelas.py. Nao editar a mao.",
              r"\begin{table}[htb]", r"\scriptsize"]
    linhas += bloco(_df_ambiente(vm), LEGENDA_AMBIENTE, "tab:ambiente", col)
    linhas.append(r"\hfill")
    linhas += bloco(_df_desenho(desenho), LEGENDA_DESENHO, "tab:desenho", col)
    linhas.append(r"\end{table}")
    destino = Path(destino)
    destino.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return destino


def tabela_metricas(destino: Path) -> Path:
    """Métricas pré-definidas para o projeto experimental."""
    itens = [
        (
            "Latência de quadro",
            "liberação até fim da codificação e envio",
            "cgserver",
            "microseg.",
        ),
        (
            "Entrega no prazo",
            "quadros no prazo sobre os períodos da janela, com os descartados",
            "cgserver",
            "%",
        ),
        ("Prazos perdidos", "fração com latência maior que o período", "cgserver", "%"),
        ("FPS efetivo", "quadros entregues por segundo", "cgserver", "fps"),
        (
            "Espera na fila",
            "tempo pronto aguardando CPU por quadro",
            "schedstat",
            "microseg. por quadro",
        ),
        ("Preempções", "trocas involuntárias por quadro", "getrusage", "por quadro"),
        ("Pressão de CPU", "tempo de espera por CPU no sistema", "PSI", "%"),
        ("Estrangulamento", "períodos e tempo sob cota", "cpu.stat", "contagem e microseg."),
    ]
    return escrever_tabela(
        pd.DataFrame(itens, columns=["Métrica", "Definição", "Origem", "Unidade"]),
        destino,
        legenda="Métricas, origem e unidade de coleta.",
        rotulo_ref="tab:metricas",
        alinhamento=(r">{\raggedright\arraybackslash}p{2.6cm}"
                     r">{\raggedright\arraybackslash}p{4.3cm}"
                     r">{\raggedright\arraybackslash}p{1.8cm}"
                     r">{\raggedright\arraybackslash}p{3.0cm}"),
    )
