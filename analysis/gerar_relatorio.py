#!/usr/bin/env python3
"""Transforma uma rodada bruta em figuras, tabelas e um relatório de leitura.

Uso:
    gerar_relatorio.py [RUN_ID | caminho] [--saida DIR] [--sem-copia]

Sem argumento, usa a rodada mais recente concluída pelo driver.

O que sai daqui vai direto para o artigo: as figuras em PDF para
``article/figuras/`` e as tabelas em LaTeX para ``article/tabelas/``. O
relatório em Markdown fica junto dos dados brutos e serve para o grupo ler o
resultado antes de escrever o texto.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

# O pacote de análise vive em analysis/src e não é instalado como dependência,
# então o caminho precisa entrar em sys.path antes do import. Daí o E402
# silenciado nas duas linhas seguintes.
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "analysis" / "src"))

from analise import carregar, graficos, tabelas  # noqa: E402
from analise import estatistica as est  # noqa: E402

MS = 1000.0


def resolver_rodada(alvo: str | None) -> Path:
    dir_raw = RAIZ / "data" / "raw"
    if not alvo:
        return carregar.ultima_rodada(dir_raw)
    caminho = Path(alvo)
    if caminho.is_dir():
        return caminho
    candidato = dir_raw / alvo
    if candidato.is_dir():
        return candidato
    raise SystemExit(f"rodada não encontrada: {alvo}")


def _linha_ambiente(rodada) -> str:
    return rodada.descrever_ambiente()


def gerar(rodada, dir_figuras: Path, dir_tabelas: Path) -> dict:
    """Produz todas as figuras e tabelas; devolve o que foi gerado."""
    q = rodada.quadros
    if q.empty:
        raise SystemExit(f"a rodada {rodada.run_id} não tem quadros; verifique execucao.log")

    nota = _linha_ambiente(rodada)
    gerados: dict[str, list] = {"figuras": [], "tabelas": []}

    # --- estatística ---------------------------------------------------------
    latencia_por_rep = est.por_repeticao(q, "latencia_us")
    latencia_agregada = est.entre_repeticoes(latencia_por_rep)
    espera_por_rep = est.por_repeticao(q, "espera_runqueue_us")
    ctx_por_rep = est.por_repeticao(q, "ctx_involuntario")
    taxas = est.taxa_prazos_perdidos(q)

    espera_agg = (espera_por_rep.groupby(["contencao", "mitigacao"], dropna=False)["media"]
                  .mean().reset_index())
    ctx_agg = (ctx_por_rep.groupby(["contencao", "mitigacao"], dropna=False)["media"]
               .mean().reset_index())

    # --- figuras -------------------------------------------------------------
    niveis = [c for c in rodada.niveis_contencao if int(c) > 0]
    for nivel in niveis:
        gerados["figuras"] += graficos.ecdf_latencia(
            q, dir_figuras / f"ecdf-latencia-contencao-{int(nivel)}", contencao=nivel, nota=nota)

    gerados["figuras"] += graficos.percentis_com_ic(
        latencia_agregada, dir_figuras / "percentis-latencia", nota=nota)
    gerados["figuras"] += graficos.serie_temporal(
        q, dir_figuras / "serie-temporal-latencia", repeticao=1, nota=nota)
    gerados["figuras"] += graficos.espera_runqueue(
        espera_por_rep, dir_figuras / "espera-runqueue", nota=nota)
    gerados["figuras"] += graficos.prazos_perdidos(
        taxas, dir_figuras / "prazos-perdidos", nota=nota)
    gerados["figuras"] += graficos.mecanismo_versus_latencia(
        espera_por_rep, latencia_por_rep, dir_figuras / "mecanismo-versus-latencia", nota=nota)
    if not rodada.sistema.empty:
        gerados["figuras"] += graficos.pressao_cpu(
            rodada.sistema, dir_figuras / "pressao-cpu-psi", nota=nota)

    # --- tabelas -------------------------------------------------------------
    tabs = gerados["tabelas"]
    tabs.append(tabelas.tabela_desempenho(latencia_agregada, dir_tabelas / "desempenho.tex"))
    tabs.append(tabelas.tabela_mecanismo(espera_agg, ctx_agg, dir_tabelas / "mecanismo.tex"))
    if rodada.manifesto_inicial:
        tabs.append(tabelas.tabela_ambiente(rodada.manifesto_inicial,
                                            dir_tabelas / "ambiente.tex"))
    if rodada.desenho:
        tabs.append(tabelas.tabela_desenho(rodada.desenho, dir_tabelas / "desenho.tex"))

    gerados["estatistica"] = {
        "latencia_por_rep": latencia_por_rep,
        "latencia_agregada": latencia_agregada,
        "espera_por_rep": espera_por_rep,
        "taxas": taxas,
    }
    return gerados


def escrever_relatorio(rodada, resultado: dict, destino: Path) -> Path:
    """Relatório em Markdown com os números que respondem à questão de pesquisa."""
    agg = resultado["estatistica"]["latencia_agregada"].sort_values(["contencao", "mitigacao"])
    espera = resultado["estatistica"]["espera_por_rep"]
    taxas = resultado["estatistica"]["taxas"]

    espera_agg = espera.groupby(["contencao", "mitigacao"], dropna=False)["media"].mean()
    taxas_agg = taxas.groupby(["contencao", "mitigacao"], dropna=False)["perdidos_pct"].mean()

    linhas = [
        f"# Relatório da rodada `{rodada.run_id}`", "",
        f"Ambiente: {rodada.descrever_ambiente()}", "",
        "## Latência de quadro por configuração", "",
        "| Configuração | Repetições | Média (ms) | p95 (ms) | p99 (ms) | "
        "Espera na runqueue (ms/quadro) | Prazos perdidos (%) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for _, r in agg.iterrows():
        chave = (r["contencao"], r["mitigacao"])
        nome = ("baseline, sem carga" if int(r["contencao"]) == 0
                else f"{r['mitigacao']}, {int(r['contencao'])} concorrentes")
        p95 = r.get("p95", float("nan")) / MS
        p99 = r.get("p99", float("nan")) / MS
        espera = espera_agg.get(chave, float("nan")) / MS
        perdidos = taxas_agg.get(chave, float("nan"))
        linhas.append(
            f"| {nome} | {int(r.get('repeticoes', 0))} | {r['media'] / MS:.2f} "
            f"| {p95:.2f} | {p99:.2f} | {espera:.3f} | {perdidos:.1f} |"
        )

    # Comparação direta entre baseline, perturbação e a melhor mitigação.
    linhas += ["", "## Leitura", ""]
    base = agg[agg["contencao"] == 0]
    perturb = agg[(agg["contencao"] > 0) & (agg["mitigacao"] == "nenhuma")]
    if not base.empty and not perturb.empty:
        b, p = base.iloc[0], perturb.iloc[-1]
        linhas.append(
            f"- A contenção elevou o p99 da latência de quadro de {b['p99'] / MS:.2f} ms para "
            f"{p['p99'] / MS:.2f} ms, uma variação de "
            f"{est.degradacao_relativa(b['p99'], p['p99']):.0f}%."
        )
        linhas.append(
            f"- A média foi de {b['media'] / MS:.2f} ms para {p['media'] / MS:.2f} ms "
            f"({est.degradacao_relativa(b['media'], p['media']):.0f}%). "
            "Se a variação do p99 for maior que a da média, a contenção afeta a cauda "
            "mais do que o caso típico, que é o comportamento esperado pela hipótese."
        )
        mitigadas = agg[(agg["contencao"] > 0) & (agg["mitigacao"] != "nenhuma")]
        if not mitigadas.empty:
            melhor = mitigadas.loc[mitigadas["p99"].idxmin()]
            linhas.append(
                f"- A mitigação mais eficaz foi `{melhor['mitigacao']}`, com p99 de "
                f"{melhor['p99'] / MS:.2f} ms, recuperando "
                f"{100 * (p['p99'] - melhor['p99']) / max(p['p99'] - b['p99'], 1):.0f}% "
                "da degradação em relação ao baseline."
            )

    estabilidade = est.estabilidade_ambiente(rodada.sistema)
    if estabilidade:
        linhas += ["", "## Estabilidade do ambiente durante a coleta", ""]
        for chave, valor in estabilidade.items():
            linhas.append(f"- `{chave}`: {valor:.1f}")
        linhas.append("")
        linhas.append(
            "Amplitude grande de temperatura ou de frequência indica que parte da variação "
            "observada é deriva do hospedeiro, e não efeito do tratamento. Nesse caso, "
            "aumente o resfriamento entre repetições em `config/experimento.yaml`."
        )

    linhas += ["", "## Arquivos gerados", ""]
    for f in resultado["figuras"]:
        linhas.append(f"- `{Path(f).name}`")
    for t in resultado["tabelas"]:
        linhas.append(f"- `{Path(t).name}`")

    destino.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return destino


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("rodada", nargs="?", help="RUN_ID ou caminho; padrão: a mais recente")
    ap.add_argument("--saida", type=Path, default=RAIZ / "analysis")
    ap.add_argument("--copiar", action="store_true",
                    help="copia figuras e tabelas para article/ (desligado por padrão: "
                         "o artigo usa as saídas de gerar_resultados.py, e ambiente.tex e "
                         "desenho.tex daqui sobrescreveriam as tabelas de planejamento)")
    args = ap.parse_args()

    dir_rodada = resolver_rodada(args.rodada)
    print(f"rodada: {dir_rodada.name}")

    rodada = carregar.carregar_rodada(dir_rodada)
    print(f"quadros: {len(rodada.quadros)} | configurações: "
          f"{rodada.quadros['config_id'].nunique() if not rodada.quadros.empty else 0}")

    dir_figuras = args.saida / "figuras"
    dir_tabelas = args.saida / "tabelas"
    resultado = gerar(rodada, dir_figuras, dir_tabelas)

    relatorio = escrever_relatorio(rodada, resultado, dir_rodada / "relatorio.md")

    if args.copiar:
        for origem, destino in ((dir_figuras, RAIZ / "article" / "figuras"),
                                (dir_tabelas, RAIZ / "article" / "tabelas")):
            destino.mkdir(parents=True, exist_ok=True)
            for arq in origem.glob("*.pdf"):
                shutil.copy2(arq, destino / arq.name)
            for arq in origem.glob("*.tex"):
                shutil.copy2(arq, destino / arq.name)

    n_pdf = len([f for f in resultado["figuras"] if str(f).endswith(".pdf")])
    print(f"figuras: {n_pdf} em {dir_figuras}")
    print(f"tabelas: {len(resultado['tabelas'])} em {dir_tabelas}")
    print(f"relatório: {relatorio}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
