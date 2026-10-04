#!/usr/bin/env python3
"""Cria um ZIP mínimo e reproduzível para a versão introdutória no Overleaf."""

from __future__ import annotations

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

RAIZ = Path(__file__).resolve().parent.parent
ARTIGO = RAIZ / "article"
DESTINO = RAIZ / "article-overleaf.zip"

FIXOS = ["main.tex", "referencias.bib", "sbc-template.sty", "sbc.bst"]
TABELAS = ["ambiente.tex", "desenho.tex", "metricas.tex", "parametros.tex"]


def arquivos() -> list[Path]:
    selecionados = [ARTIGO / nome for nome in FIXOS]
    selecionados.extend(sorted((ARTIGO / "secoes").glob("*.tex")))
    selecionados.extend(ARTIGO / "tabelas" / nome for nome in TABELAS)
    selecionados.append(ARTIGO / "figuras" / "arquitetura.pdf")
    ausentes = [caminho for caminho in selecionados if not caminho.is_file()]
    if ausentes:
        faltas = ", ".join(str(c.relative_to(RAIZ)) for c in ausentes)
        raise SystemExit(f"arquivos obrigatórios ausentes: {faltas}")
    return selecionados


def main() -> int:
    with ZipFile(DESTINO, "w", compression=ZIP_DEFLATED, compresslevel=9) as pacote:
        for caminho in arquivos():
            nome = caminho.relative_to(ARTIGO).as_posix()
            info = ZipInfo(nome, date_time=(2026, 10, 4, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            pacote.writestr(info, caminho.read_bytes())
    print(f"gerado: {DESTINO.name} ({DESTINO.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
