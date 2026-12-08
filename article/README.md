# Artigo

O diretório espelha o projeto do professor no Overleaf e usa a classe SBC
fornecida por ele. O repositório é a fonte de verdade: alterações devem ser
feitas aqui e reenviadas ao Overleaf.

## Compilação

- Oficial: pdfLaTeX no Overleaf, com `main.tex` como arquivo principal.
- Validação local leve: `tectonic main.tex` dentro deste diretório. O Tectonic
  usa XeTeX, e o caractere `º` sai como `ž` só na prévia local; no pdfLaTeX do
  Overleaf ele sai certo.
- Pacotes oficiais: `sbc-template.sty` e `sbc.bst`, copiados do projeto do
  professor.

## De onde vem cada arquivo

| Arquivo | Origem |
|---|---|
| `secoes/*.tex`, `main.tex`, `referencias.bib` | escritos à mão |
| `tabelas/parametros.tex`, `tabelas/ambiente-desenho.tex`, `figuras/arquitetura.pdf` | `analysis/gerar_planejamento.py` (`make planejamento`) |
| `tabelas/validacao-vm-macros.tex` | `analysis/validacao_vm.py` |
| `tabelas/piloto-macros.tex` | `analysis/gerar_entregavel3.py` |
| `tabelas/resultados-*.tex`, `figuras/resultados-*.pdf` | `analysis/gerar_resultados.py` |
| `tabelas/complementar-*.tex` | `analysis/gerar_complementar.py` |

Tudo em `figuras/` e `tabelas/` é gerado. Não edite números diretamente nesses
arquivos nem somente na interface do Overleaf; `make resultados`, na raiz,
regenera todos os resultados a partir dos dados versionados.

Desde o 5º Entregável, o diretório tem só os arquivos que o `main.tex` usa. As
Partes I do 2º e do 3º Entregáveis e as tabelas e figuras do piloto e da
validação da VM continuam no histórico do git e nas versões rotuladas do
Overleaf (`2o Entregavel`, `3o Entregavel`, `4o Entregavel`). Os geradores de
planejamento e do 3º Entregável ainda gravam algumas delas aqui quando
executados; elas não entram no PDF.

## Geração e envio

```bash
make resultados    # tabelas, figuras e macros de resultados
make overleaf      # gera article-overleaf.zip com os arquivos que o main.tex usa
```

Para atualizar o projeto
`20262_cbes_so_grupo9_tema_2_1_Carlos_Alan_Thalyson`: rotule a versão atual no
History, suba só os arquivos novos ou alterados, compile com pdfLaTeX, compare
com a prévia do Tectonic e rotule a versão nova.
