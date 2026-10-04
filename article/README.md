# Artigo

O artigo é escrito no formato da Sociedade Brasileira de Computação e compilado
no Overleaf, conforme o roteiro da disciplina. Não há compilação local de LaTeX
neste repositório.

## Por que os arquivos da classe SBC não estão aqui

`sbc-template.sty` e `sbc.bst` não têm uma cópia pública estável que possa ser
baixada por script de forma confiável. Eles vêm com o template oficial no
Overleaf, e é de lá que devem sair.

## Como montar o projeto no Overleaf

1. Abra o [template SBC](https://www.overleaf.com/latex/templates/sbc-conferences-template-updated-sbc-template-dot-sty-v2017/pyhttxftxjqn)
   e clique em *Open as Template*. O projeto já vem com `sbc-template.sty` e
   `sbc.bst`.
2. Apague os arquivos de exemplo, preservando `sbc-template.sty` e `sbc.bst`.
3. Envie o conteúdo desta pasta: `main.tex`, `referencias.bib`, e as pastas
   `secoes/`, `figuras/` e `tabelas/`.
4. Em *Menu > Compiler*, confirme que está em pdfLaTeX.
5. Compile. O `main.tex` já traz o preâmbulo, o resumo, o abstract e os
   `\input{}` de todas as seções.

## Como manter os dois lados em sincronia

O Overleaf oferece um repositório git por projeto, em *Menu > Git*. Com ele:

```bash
git remote add overleaf https://git.overleaf.com/<id-do-projeto>
git subtree push --prefix=article overleaf master   # envia o artigo
```

Quem preferir evitar `subtree` pode simplesmente copiar os arquivos alterados
pela interface web. O que não pode acontecer é alguém editar um número à mão no
Overleaf: veja abaixo.

## Figuras e tabelas são geradas, nunca editadas

Tudo em `figuras/` e `tabelas/` é produzido por `make analisar` a partir dos
dados brutos. Editar esses arquivos à mão quebra a rastreabilidade entre o
número publicado e a execução que o produziu, e a próxima análise desfaz a
edição de qualquer forma.

Para atualizar o artigo depois de uma nova coleta:

```bash
make analisar          # regenera figuras e tabelas e as copia para article/
# depois envie article/figuras e article/tabelas para o Overleaf
```

## Estrutura das seções

| Arquivo | Seção | Entregável em que fica pronta |
|---|---|---|
| `00-resumo.tex`, `00-abstract.tex` | Resumo e Abstract | 5º |
| `01-introducao.tex` | Introdução | 2º |
| `02-fundamentacao.tex` | Fundamentação Teórica | 2º |
| `03-trabalhos-relacionados.tex` | Trabalhos Relacionados | 4º |
| `04-metodologia.tex` | Metodologia Experimental | 2º |
| `05-resultados.tex` | Resultados | 4º |
| `06-discussao.tex` | Discussão | 4º |
| `07-ameacas.tex` | Ameaças à Validação | 4º |
| `08-conclusoes.tex` | Conclusões | 5º |

Os pontos que dependem de decisão do grupo estão marcados com `TODO(grupo)` no
próprio texto. Para listá-los:

```bash
grep -rn "TODO(grupo)" article/
```
