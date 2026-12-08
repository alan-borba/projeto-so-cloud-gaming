# Teste complementar da cota (5º Entregável)

Registrado em 08/12/2026, **antes** da coleta. O desenho está em
`config/complementar-cota.yaml`, o perfil novo em
`config/perfis/cpu_max_10ms.yaml` e a análise em
`analysis/gerar_complementar.py`.

## Por que este teste

No 4º Entregável, a cota do `cpu.max` (200% para a carga inteira, período de
100 ms) recuperou 84–89% da entrega no prazo, mas pouco do p99. O artigo explica
isso assim: a carga gasta a cota usando a partição inteira no começo de cada
período de 100 ms, e só então é estrangulada; nesse trecho o servidor divide a
CPU e perde prazos. A concentração das perdas em uma ou duas das seis posições
do período sustenta a explicação, mas ela ainda é dedução. Se estiver certa, um
período menor que o prazo do quadro deve espalhar o estrangulamento dentro de
cada quadro e proteger a latência.

## Desenho

Mesmo workload, partição, aquecimento, janela, resfriamento e porteiro da coleta
definitiva. Cinco configurações com 10 repetições cada, em ordem sorteada com a
semente 20262:

| Contenção | Mitigação | Papel |
|---|---|---|
| 0 | nenhuma | baseline da sessão, para comparar com a definitiva |
| 4 e 8 | `cpu_max` (período de 100 ms) | a cota do 4º Entregável, refeita na mesma sessão |
| 4 e 8 | `cpu_max_10ms` (período de 10 ms) | o tratamento novo |

A cota é a mesma (200%); só muda o período. A comparação principal é entre as
duas cotas, que rodam intercaladas na mesma sessão da VM.

## Previsões concorrentes

Notação: W é a CPU por quadro do servidor (cerca de 9,55 ms com a CPU ocupada,
pela coleta definitiva); P é o período da cota; Q = 2P é a cota; m = 4 é o
número de CPUs da partição; k é o número de processos da carga na fila da CPU
do servidor (k = 1 no nível 4; k = 1 ou 2 no nível 8).

**(a) Divisão justa com estrangulamento fluido.** Enquanto não estrangulada, a
carga consome c = (m − 1) + k/(k + 1) CPUs e gasta a cota em t_u = Q/c. Nesse
trecho o servidor avança a 1/(k + 1) da velocidade; no resto do período, sozinho.
Com P menor que a duração do quadro, cada quadro atravessa períodos inteiros, e
a velocidade média do servidor é

  r = [t_u/(k + 1) + (P − t_u)] / P,

com latência média perto de W/r:

- nível 4 (k = 1): c = 3,5, t_u ≈ 0,57P, r ≈ 0,71, latência ≈ 1,40W ≈ 13,4 ms;
  o pior caso de fase dá cerca de 14,8 ms, abaixo do prazo de 16,7 ms;
- nível 8 (k = 2): c ≈ 3,67, t_u ≈ 0,55P, r ≈ 0,64, latência ≈ 1,57W ≈ 15,0 ms,
  com pior caso perto do prazo; com k = 1, como no nível 4.

Com P = 100 ms o mesmo modelo dá a mesma média, mas concentrada: quadros no
começo do período levam cerca de 2W e os do fim, W, que é o padrão observado no
4º Entregável.

**(b) Fatia local do controle de banda.** O kernel não entrega a cota de forma
contínua: cada CPU recebe tempo do grupo em fatias de
`sched_cfs_bandwidth_slice_us` (5 ms por padrão). Com P = 10 ms e Q = 20 ms, as
quatro CPUs podem pegar a cota inteira de uma vez. Na CPU do servidor, a carga
roda à metade da velocidade, e sua fatia de 5 ms dura o período inteiro; ela
pode nunca ser estrangulada ali. Nesse caso o servidor continua dividindo a CPU,
a latência fica perto de 2W (cerca de 19 ms) no nível 4, como sem mitigação, e o
período curto fica pior que o de 100 ms.

## Critério, fixado antes da coleta

Família de Holm com 4 comparações (`cpu_max_10ms` contra `cpu_max`, no p99 e na
entrega no prazo, nos níveis 4 e 8), com Mann–Whitney bilateral e delta de
Cliff, sempre na repetição como unidade.

- **(a) sustentada** se, no nível 4, o p99 com 10 ms ficar abaixo do prazo e
  menor que com 100 ms (δ ≤ −0,474, efeito grande, e p de Holm < 0,05), e a
  entrega no prazo com 10 ms for de pelo menos 99%.
- **(b) sustentada** se, no nível 4, o p99 com 10 ms não for menor que com
  100 ms e a espera na fila por quadro com 10 ms ficar perto de W.
- Fora desses dois casos, o resultado é **parcial** e será descrito como tal.
- O nível 8 é descritivo: compara-se a latência média com o intervalo previsto
  por (a).

Comparabilidade da sessão: o baseline e a cota de 100 ms desta sessão são
comparados com os da coleta definitiva (diferença de p99 e Mann–Whitney). A
sessão roda no hospedeiro já com o kernel 7.3.6 (a definitiva foi no 7.2.15); o
convidado continua no 7.2.11. O valor de `sched_cfs_bandwidth_slice_us` do
convidado é registrado antes da coleta.

O sentinela de interferência do hospedeiro e o porteiro de temporização são os
mesmos da coleta definitiva.

## Resultado (acrescentado depois da coleta, em 08/12/2026)

Esta seção foi escrita depois da coleta. O texto acima ficou como foi
registrado no commit anterior a ela.

A rodada `20261208-011949__complementar-cota__gcb9d72b__c71d64132` teve 50 de 50
execuções válidas, nenhuma sinalizada pelo sentinela; o porteiro aprovou a
sessão na primeira tentativa. Pelo critério acima, o veredito é **parcial**
(`data/processed/<RUN>/veredito.txt`):

- no nível 4, o período de 10 ms reduziu o p99 e os prazos perdidos em relação
  ao de 100 ms, com efeito grande e p de Holm abaixo de 0,05, mas o p99 ficou
  acima do prazo e a entrega no prazo abaixo de 99%, então (a) não se sustenta;
- o p99 caiu e a espera na fila por quadro ficou longe de W, então (b) também
  não se sustenta;
- no nível 8, os dois períodos não diferiram;
- a latência média com 10 ms ficou perto da prevista por (a), mas a disputa se
  distribuiu entre os quadros em vez de sumir.

Os números estão em `article/tabelas/complementar-macros.tex` e nos CSVs de
`data/processed/<RUN>/`; a interpretação, na Seção 6.2 do artigo.
