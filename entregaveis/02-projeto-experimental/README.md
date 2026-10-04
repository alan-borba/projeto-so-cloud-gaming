# 2º Entregável — Projeto Experimental

## O que o enunciado pede

- [ ] arquitetura do ambiente experimental
- [ ] hardware e software
- [ ] fatores e configurações que serão comparados
- [ ] workloads (cargas de trabalho)
- [ ] métricas
- [ ] ferramentas de medição
- [ ] quantidade de repetições
- [ ] procedimento experimental
- [ ] primeira versão no Overleaf com Introdução, Fundamentação Teórica e
      Metodologia Experimental

## De onde tirar cada item, sem escrever do zero

| Item pedido | Já existe em |
|---|---|
| Arquitetura do ambiente | `docs/tema-2.1-cloud-gaming.md` |
| Hardware e software | `make analisar` gera `article/tabelas/ambiente.tex` |
| Fatores e configurações | `config/experimento.yaml`, seção `fatores` |
| Workloads | `scripts/workload/cgserver.c` e `carga_concorrente.sh` |
| Métricas | `docs/metodologia.md`, seção de métricas |
| Ferramentas de medição | `scripts/collect/amostrador.sh` |
| Repetições | `config/experimento.yaml`, chave `repeticoes` |
| Procedimento | `scripts/executar_experimento.sh` e `docs/metodologia.md` |
| Introdução, Fundamentação, Metodologia | `article/secoes/01`, `02` e `04` |

Para gerar a tabela de desenho e a de ambiente com os valores correntes:

```bash
make piloto && make analisar
```

## Antes de entregar

1. Resolver todos os `TODO(grupo)` das seções 1, 2 e 4 do artigo.
2. Conferir que `config/experimento.yaml` reflete o desenho acordado.
3. Rodar `make plano` e colar o resumo do desenho no texto.
