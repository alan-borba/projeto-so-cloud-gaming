# Artigo

O diretório espelha o projeto do professor no Overleaf e usa a classe SBC
fornecida por ele. O repositório é a fonte de verdade: alterações devem ser
feitas aqui e reenviadas ao Overleaf.

## Compilação

- Oficial: pdfLaTeX no Overleaf, com `main.tex` como arquivo principal.
- Validação local leve: `tectonic main.tex` dentro deste diretório.
- Pacotes oficiais: `sbc-template.sty` e `sbc.bst`, copiados do projeto do
  professor.

Para o 2º Entregável, `\versaocompletafalse` inclui apenas Introdução,
Fundamentação Teórica e Metodologia Experimental. A partir do 4º Entregável,
troque por `\versaocompletatrue`.

## Geração e envio

```bash
make planejamento  # tabelas e arquitetura desta entrega
make overleaf      # gera article-overleaf.zip
```

Envie o ZIP primeiro a um projeto de teste e compile com pdfLaTeX. Depois,
atualize o projeto
`20262_cbes_so_grupo9_tema_2_1_Carlos_Alan_Thalyson`, compile e rotule a versão.

Tudo em `figuras/` e `tabelas/` é gerado. Não edite números diretamente nesses
arquivos nem somente na interface do Overleaf.
