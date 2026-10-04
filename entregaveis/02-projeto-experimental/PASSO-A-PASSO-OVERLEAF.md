# Publicação da versão introdutória no Overleaf

O pacote `article-overleaf.zip` já foi compilado a partir de uma extração limpa.
Ele contém `main.tex`, a bibliografia, a classe SBC, as seções, as três tabelas
de planejamento e a figura de arquitetura. Não contém os gráficos do piloto.

## Ensaio em projeto próprio

1. Rode `make planejamento && make overleaf` na raiz do repositório.
2. No Overleaf, escolha **New Project → Upload Project** e envie
   `article-overleaf.zip`.
3. Em **Menu**, selecione **pdfLaTeX** e `main.tex` como documento principal.
4. Compile e confirme que não há erro, `??` nem `[?]`.

## Projeto do professor

1. Abra `20262_cbes_so_grupo9_tema_2_1_Carlos_Alan_Thalyson`.
2. Se houve edição depois de 04/10/2026, baixe uma cópia em
   **Menu → Download → Source**.
3. Preserve `sbc-template.sty` e `sbc.bst`. Remova apenas os arquivos de exemplo
   (`fig1.jpg`, `fig2.jpg`, `table.jpg` e `sbc-template.bib`).
4. Substitua `main.tex` e `referencias.bib`. Crie ou atualize as pastas
   `secoes`, `tabelas` e `figuras` com o conteúdo correspondente do ZIP.
5. Selecione **pdfLaTeX** e `main.tex`; compile.
6. Confira título, três autores, três e-mails, *Abstract*, *Resumo*, Introdução,
   Fundamentação Teórica, Metodologia Experimental e referências.
7. Confirme que tabelas e figura respeitam as margens e que não existem `??`,
   `[?]` ou números do piloto de 08/09/2026.
8. Em **History → Label this version**, use
   `2o Entregavel - 05/10/2026`.
9. Baixe o PDF oficial e salve como `artigo-v1.pdf` neste diretório.

Somente os passos no projeto do professor exigem a conta autenticada do grupo.
