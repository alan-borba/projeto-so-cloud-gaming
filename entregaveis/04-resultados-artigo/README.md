# 4º Entregável — Resultados e Artigo Preliminar

## O que o enunciado pede

- [x] conjunto completo de resultados: 190 de 190 execuções válidas
- [x] tratamento estatístico: IC por bootstrap, Mann–Whitney, delta de Cliff e Holm
- [x] gráficos: `article/figuras/resultados-*.pdf`
- [x] tabelas: `article/tabelas/resultados-*.tex`
- [x] resposta preliminar às questões de pesquisa: Discussão e Conclusões
- [x] artigo com a estrutura completa: 17 páginas no formato SBC

## Rodadas usadas

| Papel | Diretório |
|---|---|
| Validação do convidado | `data/validacao-vm/20261110-210730__vm-e4` |
| Teste de aceite (18 execuções curtas) | `data/raw/20261110-210856__aceite-e4__ge28b397__cca3190a3` |
| Coleta definitiva (190 execuções) | `data/raw/20261110-212011__definitiva__g5661a1b__c2b626895` |
| Fatia do escalonador no convidado | `data/validacao-vm/20261111-escalonador-pos-coleta` |

A coleta começou às 21:20 de 10/11 e terminou às 02:08 de 11/11. O porteiro
aprovou a sessão na primeira tentativa, nenhuma execução precisou de nova
tentativa e o sentinela não sinalizou nenhuma.

## Como reproduzir

Coleta, no hospedeiro (detalhes no `README.md` da raiz):

```bash
sudo -E scripts/env/fixar_host.sh
scripts/vm/vm.sh iniciar && scripts/vm/vm.sh sincronizar
scripts/vm/coleta.sh --config config/experimento.yaml --rotulo definitiva
sudo -E scripts/env/restaurar_host.sh
```

Análise e artigo:

```bash
.venv/bin/python analysis/gerar_resultados.py \
  data/raw/20261110-212011__definitiva__g5661a1b__c2b626895 \
  --aceite data/raw/20261110-210856__aceite-e4__ge28b397__cca3190a3 \
  --validacao data/validacao-vm/20261110-210730__vm-e4 \
  --escalonador data/validacao-vm/20261111-escalonador-pos-coleta/escalonador.txt
cd article && tectonic main.tex          # prévia local
python3 scripts/empacotar_overleaf.py    # ZIP para o Overleaf
```

## Resultados principais

- **RQ1**: com 2 processos concorrentes nada muda; com 4, o p99 sobe 85% e a
  entrega no prazo cai para 0,1%; com 8, o p99 sobe 181%. A latência segue
  W(k+1), com W ≈ 9,6 ms de CPU por quadro e k processos na fila do servidor.
- **RQ2**: isolamento e prioridade voltam ao baseline; peso devolve a entrega
  no prazo, com espera residual de até uma fatia do escalonador (2,1 ms); a
  cota recupera 84–89% da entrega, mas pouco do p99; afinidade não recupera.
- **H1**: sustentada pelo critério (razão 1,07 e 1,61), mas por troca de regime,
  não por cauda de eventos raros.
- **H2**: sustentada (δ = −1), com vantagem de pouco mais de 1 ms no p99.

Os números acima são só um resumo; os do artigo saem todos de
`article/tabelas/resultados-macros.tex`.
