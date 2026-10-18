# Validação da VM no notebook do Alan — 18/10/2026

- `hospedeiro.json`, `hospedeiro.csv`: estado do hospedeiro e temperatura e
  frequência antes e depois de cada execução.
- `ameacas/<condição>/rep<N>/`: baseline do servidor dentro da VM, medido às
  15:54–16:01, com governador `performance` e turbo desligado no hospedeiro.
- `validacao/`: mecanismos do convidado. Esta é a segunda execução de
  `validar_convidado.sh`, às 16:05, refeita só para corrigir a acentuação e a
  vírgula decimal do texto das evidências. Os resultados (sim/não) dos 20 itens
  são idênticos aos da primeira execução, das 15:53.
- `relatorio.md`, `resumo-*.csv`: gerados por `analysis/validacao_vm.py`.
