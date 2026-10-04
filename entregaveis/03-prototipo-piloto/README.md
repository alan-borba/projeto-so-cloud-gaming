# 3º Entregável — Protótipo e Experimento Piloto

## O que o enunciado pede

- [ ] ambiente funcionando
- [ ] scripts iniciais
- [ ] execução automatizada
- [ ] coleta de métricas
- [ ] conjunto preliminar de dados
- [ ] pelo menos um gráfico inicial

## Como produzir tudo em um comando

```bash
make setup       # compila o workload e prepara o ambiente Python
make verificar   # confirma que a máquina está apta
make piloto      # rodada curta com config/piloto.yaml
make analisar    # figuras, tabelas e relatório
```

O relatório sai em `data/raw/<run_id>/relatorio.md` e as figuras em
`analysis/figuras/`.

## O que apresentar

| Item | Onde está |
|---|---|
| Ambiente funcionando | saída de `make verificar` |
| Scripts | `scripts/`, com o driver em `executar_experimento.sh` |
| Execução automatizada | `data/raw/<run_id>/plano.tsv` e `execucao.log` |
| Coleta de métricas | `quadros.csv`, `sistema.csv`, `processo.csv` |
| Dados preliminares | `data/raw/<run_id>/resumo.csv` |
| Gráfico inicial | `analysis/figuras/ecdf-frame-time-*.pdf` |

## O ponto do marco

O objetivo declarado no roteiro é identificar problemas metodológicos antes da
coleta definitiva. Vale usar o piloto para verificar, especificamente:

1. A perturbação produz efeito mensurável? Se a diferença entre baseline e
   perturbação for pequena, aumente `carga.workers` ou reduza a partição.
2. A amplitude de temperatura e de frequência no relatório está pequena? Se não,
   aumente `execucao.resfriamento_s`.
3. Todas as mitigações do desenho estão de fato disponíveis? Confirme com
   `make capacidades`.
