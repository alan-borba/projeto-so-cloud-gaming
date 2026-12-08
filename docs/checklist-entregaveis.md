# Checklist dos entregáveis

Estado final, em 08/12/2026. Cada entregável tem sua pasta em `entregaveis/`,
e o Overleaf do professor tem uma versão rotulada para cada um a partir do 2º.

## 1º — Definição do Projeto

Entregue em 09/09/2026 e aprovado integralmente. O PDF entregue está em
`entregaveis/01-definicao/entregue/entregavel1.pdf`.

## 2º — Projeto Experimental

Entregue em 05/10/2026: documento com os oito itens do enunciado e primeira
versão do artigo no Overleaf (Introdução, Fundamentação e Metodologia).
Rótulo no Overleaf: `2o Entregavel - 05/10/2026`.

## 3º — Protótipo e Experimento Piloto

Piloto com as 19 configurações × 3 repetições de 20 s, na VM
(`data/raw/20261019-020425__piloto__g8885ce9__c9f9db5a7`), validação do
convidado e primeiro gráfico. Relato em
`entregaveis/03-prototipo-piloto/execucao-na-vm-alan.md`. Rótulo no Overleaf:
`3o Entregavel - 31/10/2026`. Os números do piloto de 08/09/2026, anterior à
VM, não são confiáveis e não entram em nada.

## 4º — Resultados e Artigo Preliminar

Coleta definitiva com 190 de 190 execuções válidas, tratamento estatístico,
gráficos, tabelas e artigo completo. Detalhes em
`entregaveis/04-resultados-artigo/README.md`. Rótulo no Overleaf:
`4o Entregavel - 11/11/2026`.

## 5º — Artigo Final

| Item do enunciado | Onde |
|---|---|
| artigo científico em PDF | `entregaveis/05-artigo-final/` |
| projeto completo no Overleaf | projeto do professor, rótulo `5o Entregavel - 08/12/2026` |
| repositório com scripts e dados | <https://github.com/alan-borba/projeto-so-cloud-gaming>, com os CSVs das rodadas do artigo |
| gráficos utilizados | `article/figuras/` |
| documentação para reprodução | `README.md` da raiz, `article/README.md` e `docs/` |
| apresentação oral | dispensada pelo professor |

Novidade em relação ao 4º: o teste complementar da cota com período de 10 ms
(`docs/complementar-cota.md`), que verifica a explicação do artigo para o
comportamento do `cpu.max`.
