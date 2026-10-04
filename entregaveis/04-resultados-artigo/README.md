# 4º Entregável — Resultados e Artigo Preliminar

## O que o enunciado pede

- [ ] conjunto completo de resultados
- [ ] tratamento estatístico
- [ ] gráficos
- [ ] tabelas
- [ ] resposta preliminar às questões de pesquisa
- [ ] artigo com a estrutura completa

## Coleta definitiva

```bash
sudo -E scripts/env/fixar_host.sh        # obrigatório antes da coleta final
make verificar-estrito                   # avisos passam a bloquear
make experimento                         # cerca de 5 h no desenho atual
sudo -E scripts/env/restaurar_host.sh
make analisar
```

Confira a duração estimada antes de começar:

```bash
make plano
```

## Antes de entregar

1. Ler `data/raw/<run_id>/relatorio.md` e conferir a estabilidade do ambiente.
2. Comparar `manifesto-inicial.json` e `manifesto-final.json`; qualquer
   diferença fora do bloco `estado` merece nota nas ameaças à validação.
3. Resolver os `TODO(grupo)` das seções 3, 5, 6 e 7 do artigo.
4. Confirmar que nenhum número foi digitado à mão: todos devem vir de
   `article/tabelas/`.
