# Checklist dos entregáveis

## 1º — Definição do Projeto

Entregue em 09/09/2026 e aprovado integralmente. O PDF entregue está em
`entregaveis/01-definicao/entregue/entregavel1.pdf`.

| Item | Estado |
|---|---|
| título, integrantes, problema e motivação | aprovado |
| questão de pesquisa e hipótese | aprovadas |
| sistema avaliado e mecanismo de SO | aprovados |

## 2º — Projeto Experimental

| Item | Estado | Onde |
|---|---|---|
| arquitetura do ambiente | planejada para VirtualBox | `config/vm.yaml`, figura gerada |
| hardware e software | hospedeiro confirmado; VM planejada | `make planejamento` |
| fatores e configurações | 19 configurações | `config/experimento.yaml` |
| workloads | servidor sintético e `stress-ng` | `scripts/workload/` |
| métricas | latência de quadro como principal | `docs/metodologia.md` e artigo |
| ferramentas de medição | definidas | `scripts/collect/amostrador.sh` |
| repetições | 10 por configuração | `config/experimento.yaml` |
| procedimento experimental | definido | artigo e driver |
| Introdução | em elaboração | `article/secoes/01-introducao.tex` |
| Fundamentação Teórica | em elaboração | `article/secoes/02-fundamentacao.tex` |
| Metodologia Experimental | em elaboração | `article/secoes/04-metodologia.tex` |
| documento em PDF | em elaboração | `entregaveis/02-projeto-experimental/` |
| versão introdutória no Overleaf | publicação manual pendente | projeto do professor |

## 3º — Protótipo e Experimento Piloto

O piloto de 08/09/2026 valida somente a cadeia de scripts; seus números não são
confiáveis. O novo piloto será feito na VM depois das correções do código.

## 4º — Resultados e Artigo Preliminar

Depende da coleta definitiva. A infraestrutura de análise existe, mas será
atualizada para usar a latência de quadro como métrica principal.

## 5º — Artigo Final e Apresentação

Dependem dos resultados, da conclusão do artigo e da criação de um repositório
público.

## Decisões e pendências do grupo

- Confirmado: VM VirtualBox no notebook do Alan.
- Confirmado: recomendações metodológicas da seção 5.2 do plano.
- Confirmado: entrega de um PDF e versão introdutória no Overleaf.
- Não há regra explícita do professor sobre uso de assistentes de IA.
- Pendente: criar e informar o endereço do repositório público.
- Pendente: confirmar a plataforma de submissão e eventuais ajustes posteriores.
