#!/usr/bin/env python3
"""Cria um segundo ZIP do Overleaf com todos os itens do 2º Entregável.

O pacote introdutório original não é alterado. Esta variante acrescenta uma
apresentação detalhada e organizada do projeto experimental antes das três
seções obrigatórias do artigo.
"""

from __future__ import annotations

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

RAIZ = Path(__file__).resolve().parent.parent
ARTIGO = RAIZ / "article"
COMBINADO = RAIZ / "entregaveis" / "02-projeto-experimental" / "overleaf-completo"
DESTINO = RAIZ / "overleaf-entrega-completa.zip"

FONTES: list[tuple[Path, str]] = [
    (COMBINADO / "main.tex", "main.tex"),
    (COMBINADO / "secoes" / "00-projeto-experimental.tex",
     "secoes/00-projeto-experimental.tex"),
    (ARTIGO / "referencias.bib", "referencias.bib"),
    (ARTIGO / "sbc-template.sty", "sbc-template.sty"),
    (ARTIGO / "sbc.bst", "sbc.bst"),
]

for nome in ("00-abstract.tex", "00-resumo.tex", "01-introducao.tex",
             "02-fundamentacao.tex", "04-metodologia.tex"):
    FONTES.append((ARTIGO / "secoes" / nome, f"secoes/{nome}"))

for nome in ("ambiente.tex", "desenho.tex", "metricas.tex", "parametros.tex"):
    FONTES.append((ARTIGO / "tabelas" / nome, f"tabelas/{nome}"))

FONTES.append((ARTIGO / "figuras" / "arquitetura.pdf", "figuras/arquitetura.pdf"))


def main() -> int:
    ausentes = [origem for origem, _ in FONTES if not origem.is_file()]
    if ausentes:
        faltas = ", ".join(str(c.relative_to(RAIZ)) for c in ausentes)
        raise SystemExit(f"arquivos obrigatórios ausentes: {faltas}")

    with ZipFile(DESTINO, "w", compression=ZIP_DEFLATED, compresslevel=9) as pacote:
        for origem, nome in FONTES:
            info = ZipInfo(nome, date_time=(2026, 10, 4, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            pacote.writestr(info, origem.read_bytes())

    print(f"gerado: {DESTINO.name} ({DESTINO.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
