# Checklist dos entregáveis

Extraído dos enunciados em `../../Entregaveis/`. Cada item aponta onde o material
já existe.

## 1º — Definição do Projeto

| Item | Estado | Onde |
|---|---|---|
| título provisório | pronto | `entregaveis/01-definicao/entregavel1.md` |
| integrantes | **falta** | preencher nomes |
| problema investigado | pronto | idem |
| motivação | pronto | idem |
| questão de pesquisa | pronto, confirmar recorte | `opcoes-rq-hipotese.md` |
| hipótese | pronto | `entregavel1.md` |
| sistema avaliado | pronto | idem |
| mecanismo de SO | pronto | idem |

## 2º — Projeto Experimental

| Item | Estado | Onde |
|---|---|---|
| arquitetura do ambiente | pronto | `docs/tema-2.1-cloud-gaming.md` |
| hardware e software | gerado | `make analisar` → `tabelas/ambiente.tex` |
| fatores e configurações | pronto | `config/experimento.yaml` |
| workloads | pronto | `scripts/workload/` |
| métricas | pronto | `docs/metodologia.md` |
| ferramentas de medição | pronto | `scripts/collect/amostrador.sh` |
| repetições | pronto | `config/experimento.yaml` |
| procedimento experimental | pronto | `scripts/executar_experimento.sh` |
| Introdução no Overleaf | rascunho | `article/secoes/01-introducao.tex` |
| Fundamentação Teórica | rascunho | `article/secoes/02-fundamentacao.tex` |
| Metodologia Experimental | rascunho | `article/secoes/04-metodologia.tex` |

## 3º — Protótipo e Experimento Piloto

| Item | Estado | Onde |
|---|---|---|
| ambiente funcionando | pronto | `make verificar` |
| scripts iniciais | pronto | `scripts/` |
| execução automatizada | pronto | `make piloto` |
| coleta de métricas | pronto | `data/raw/<run_id>/` |
| dados preliminares | pronto | piloto já executado |
| ao menos um gráfico | pronto | `analysis/figuras/` |

## 4º — Resultados e Artigo Preliminar

| Item | Estado | Onde |
|---|---|---|
| resultados completos | falta a coleta definitiva | `make experimento` |
| tratamento estatístico | pronto | `analysis/src/analise/estatistica.py` |
| gráficos | pronto | `analysis/src/analise/graficos.py` |
| tabelas | pronto | `analysis/src/analise/tabelas.py` |
| resposta às RQ | falta | `article/secoes/06-discussao.tex` |
| Trabalhos Relacionados | **falta levantar referências** | `article/referencias.bib` |
| Resultados, Discussão, Ameaças | rascunho estruturado | `article/secoes/05`, `06`, `07` |

## 5º — Artigo Final e Apresentação

| Item | Estado |
|---|---|
| artigo em PDF | depende do Overleaf |
| projeto no Overleaf | falta criar |
| repositório com scripts e dados | pronto |
| gráficos utilizados | pronto |
| documentação de reprodução | pronto, `README.md` |
| apresentação oral | falta |

## O que só o grupo pode resolver

1. Nomes, matrículas e e-mails dos integrantes.
2. Recorte final da questão de pesquisa, entre as três opções propostas.
3. Referências de Trabalhos Relacionados, de 8 a 12.
4. Onde a coleta definitiva vai rodar: hospedeiro, máquina virtual ou outra
   máquina.
5. Criar o projeto no Overleaf a partir do template SBC.
