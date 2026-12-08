# 5º Entregável — Artigo Final

## O que o enunciado pede

- [x] artigo científico em PDF:
  `20262_cbes_so_grupo9_tema_2_1_Carlos_Alan_Thalyson_E5.pdf`, nesta pasta, compilado
  no Overleaf
- [x] projeto completo no Overleaf: projeto do professor, rótulo
  `5o Entregavel - 08/12/2026`
- [x] repositório com scripts e dados:
  <https://github.com/alan-borba/projeto-so-cloud-gaming>, com os CSVs por quadro
  de todas as rodadas usadas no artigo
- [x] gráficos utilizados: `article/figuras/`
- [x] documentação para reprodução: `README.md` da raiz (reproduzir só a
  análise, recriar a VM, coletar), `article/README.md` e `docs/`
- [ ] apresentação oral: dispensada pelo professor

## O que mudou em relação ao 4º Entregável

1. **Teste complementar da cota.** O artigo explicava o fraco efeito do
   `cpu.max` sobre o p99 pelo período de 100 ms da cota. O teste repetiu a cota
   com período de 10 ms, na mesma sessão que a de 100 ms, com previsões e
   critério registrados antes da coleta em `docs/complementar-cota.md`.
   Resultado na Seção 5.4 do artigo, discutido na 6.2: veredito **parcial**.
   O período de 10 ms reduziu à metade os prazos perdidos no nível 4, mas o p99
   continuou acima do prazo. A distribuição acumulada das duas cotas ficou fora
   do artigo por espaço e está em
   `data/processed/20261208-011949__complementar-cota__gcb9d72b__c71d64132/complementar-cota.pdf`.
2. **Dados no repositório.** Os CSVs por quadro, de processo, de sistema e de
   cgroup das rodadas usadas no artigo passaram a ser versionados, como o
   artigo e o README já afirmavam.
3. **Endereço do repositório no artigo**, licenças (MIT para o código, CC BY 4.0
   para dados e texto) e o repositório público.
4. **Figura de arquitetura** sem textos saindo das caixas.
5. **Reprodução com um comando:** `make resultados` regenera todas as tabelas,
   figuras e macros de resultados, idênticas byte a byte às versionadas.
6. **Overleaf limpo:** saíram os 11 arquivos que o PDF não usava (Partes I do
   2º e do 3º Entregáveis, tabelas e figuras do piloto e da validação da VM).
   Eles continuam nos rótulos anteriores e no git.

## Rodadas do teste complementar

| Papel | Diretório |
|---|---|
| Fatia do controle de banda no convidado | `data/validacao-vm/20261208-fatia-banda` |
| Aceite curto (5 execuções) | `data/raw/20261208-011521__aceite-e5__gcb9d72b__c62a0010b` |
| Teste complementar (50 execuções) | `data/raw/20261208-011949__complementar-cota__gcb9d72b__c71d64132` |

## Como reproduzir

```bash
make resultados                      # todos os resultados do artigo, a partir dos dados
cd article && tectonic main.tex      # prévia local do PDF
python3 scripts/empacotar_overleaf.py
```

Coleta do teste complementar, no hospedeiro (detalhes no `README.md` da raiz):

```bash
sudo -E scripts/env/fixar_host.sh
scripts/vm/vm.sh iniciar && scripts/vm/vm.sh sincronizar
scripts/vm/coleta.sh --config config/complementar-cota-aceite.yaml --rotulo aceite-e5
scripts/vm/coleta.sh --config config/complementar-cota.yaml --rotulo complementar-cota
sudo -E scripts/env/restaurar_host.sh
```
