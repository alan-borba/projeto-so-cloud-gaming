#!/usr/bin/env python3
"""Cria o ZIP do artigo para o Overleaf com exatamente os arquivos que ele usa.

A lista sai do próprio main.tex: segue os \\input e os \\includegraphics, de
forma recursiva, e acrescenta o estilo e a bibliografia da SBC. Assim o pacote
não fica sem um arquivo novo nem leva arquivos que o artigo não usa mais.

Uso:
    python3 scripts/empacotar_overleaf.py [--destino article-overleaf.zip]
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

RAIZ = Path(__file__).resolve().parent.parent
ARTIGO = RAIZ / "article"
FIXOS = ["main.tex", "referencias.bib", "sbc-template.sty", "sbc.bst"]
PASTA_FIGURAS = "figuras"

RE_INPUT = re.compile(r"^[^%\n]*?\\input\{([^}]+)\}", re.MULTILINE)
RE_FIGURA = re.compile(r"^[^%\n]*?\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", re.MULTILINE)


def _tex(nome: str) -> Path:
    caminho = ARTIGO / nome
    return caminho if caminho.suffix == ".tex" else caminho.with_suffix(".tex")


def _figura(nome: str) -> Path:
    base = ARTIGO / PASTA_FIGURAS / nome
    if base.suffix:
        return base
    for ext in (".pdf", ".png", ".jpg"):
        if base.with_suffix(ext).is_file():
            return base.with_suffix(ext)
    return base.with_suffix(".pdf")


def arquivos() -> list[Path]:
    """Arquivos usados pelo artigo, a partir do main.tex."""
    vistos: set[Path] = set()
    pendentes = [ARTIGO / "main.tex"]
    figuras: set[Path] = set()
    while pendentes:
        atual = pendentes.pop()
        if atual in vistos:
            continue
        vistos.add(atual)
        if not atual.is_file():
            continue
        texto = atual.read_text(encoding="utf-8")
        pendentes.extend(_tex(n) for n in RE_INPUT.findall(texto))
        figuras.update(_figura(n) for n in RE_FIGURA.findall(texto))
    selecionados = sorted(vistos | figuras | {ARTIGO / n for n in FIXOS})
    ausentes = [c for c in selecionados if not c.is_file()]
    if ausentes:
        faltas = ", ".join(str(c.relative_to(RAIZ)) for c in ausentes)
        raise SystemExit(f"arquivos obrigatórios ausentes: {faltas}")
    return selecionados


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--destino", type=Path, default=RAIZ / "article-overleaf.zip")
    args = ap.parse_args()
    lista = arquivos()
    with ZipFile(args.destino, "w", compression=ZIP_DEFLATED, compresslevel=9) as pacote:
        for caminho in lista:
            info = ZipInfo(caminho.relative_to(ARTIGO).as_posix(),
                           date_time=(2026, 11, 11, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            pacote.writestr(info, caminho.read_bytes())
    print(f"gerado: {args.destino} ({len(lista)} arquivos, "
          f"{args.destino.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
