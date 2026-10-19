# Diagnóstico dos timers da VM — 19/10/2026, notebook do Alan

O primeiro piloto (`data/raw/20261019-011838__piloto__g8885ce9__c9f9db5a7`)
terminou com 57 de 57 execuções `ok`, mas até o **baseline sem carga** perdeu
cerca de um quarto dos prazos. Na validação de 18/10, nas mesmas condições,
o baseline perdia 0,02 %. Este diretório guarda a investigação, feita entre
01:49 e 02:04, e a conclusão: a sessão do VirtualBox em que o primeiro
piloto rodou entregava os timers do convidado com atraso de dezenas a
centenas de milissegundos.

## O que os dados do primeiro piloto mostram

`analysis/atraso_despertar.py` separa o atraso de cada quadro em despertar
tardio (início real menos início do slot), espera na fila e trabalho. No
primeiro piloto, o trabalho ficou constante, com mediana perto de 10 ms em
todas as configurações. Já o despertar passou de 2 ms em cerca de 40 % dos
quadros do baseline, sem espera na fila nenhuma. O servidor não estava
disputando CPU: ele simplesmente acordava tarde.

## Medições feitas durante a investigação

Sono de 10 ms com reancoragem na grade, como o laço do cgserver, 5 s por
vCPU (procedimento hoje empacotado em `scripts/vm/medir_despertar.py`).
Atrasos em milissegundos.

| Hora (hospedeiro) | Situação | Afinidade do processo da VM | vCPU 0 p50 / p90 / p99 | vCPU 5 p50 / p99 |
|---|---|---|---|---|
| 01:51 | sessão do 1º piloto, depois dele | 0,2,4,6,8,10 | 6,99 / 263,78 / 376,40 | 4,63 / 9,92 |
| 01:55 | mesma sessão, convidado reiniciado | 0,2,4,6,8,10 | 33,46 / 472,79 / 697,28 | 4,53 / 10,15 |
| 01:57 | processo da VM novo | 0,2,4,6,8,10 | 28,96 / 474,88 / 711,56 | 4,36 / 10,46 |
| 02:00 | processo da VM novo | 0-11 | 0,23 / 0,28 / 0,45 | 0,07 / 0,12 |
| 02:01 | processo da VM novo | 1,3,5,7,9,11 | 6,91 / 259,46 / 830,57 | 4,76 / 11,01 |
| 02:02 | processo da VM novo | 0,2,4,6,8,10 | 0,43 / 0,54 / 0,82 | 0,14 / 0,32 |

O mesmo cgserver do piloto, sozinho na partição, sem carga, sem amostrador e
sem cliente (60 fps, 10 ms, iterações 31/4, 15 s medidos):

| Sessão | Quadros medidos | Descartados | Prazos perdidos | Despertar p50 / p99 (ms) |
|---|---:|---:|---:|---:|
| do 1º piloto (01:51) | 58 | 846 | 82,8 % | 175,37 / 926,16 |
| nova, de 02:02 | 900 | 0 | 0,0 % | 0,32 / 1,06 |

No hospedeiro, o mesmo teste deu p99 de 0,25 ms na CPU 2, que é uma das
CPUs da VM. O hospedeiro acordava em dia; quem atrasava era o VirtualBox.

## A evidência direta: o relógio VirtualSync

`VBoxManage debugvm projeto-so-fedora43 info clocks` mostra os relógios
internos da VM. No VirtualBox, os timers do convidado andam pelo VirtualSync.
Na sessão do 1º piloto, com o convidado ocioso, ele aparecia até 354 ms atrás
do relógio virtual, em modo "catch-up". Leituras a cada 2 s deram 0,2, 19,4,
148,8, 135,2 e 0,7 ms. Na sessão de 02:02, durante o 2º piloto, o atraso
ficou abaixo de 1 ms (`virtsync-piloto2.csv`, amostrado a cada 15 s por
`scripts/vm/amostrar_virtsync.sh`, preso aos núcleos de eficiência).

## Conclusão e o que muda no protocolo

- O estado é **por sessão do processo da VM**. Ele não depende da afinidade:
  0,2,4,6,8,10 saiu ruim uma vez e boa na outra. Reiniciar só o convidado
  não resolve. Em 5 inicializações, 3 saíram ruins e 2 boas.
- Nada dentro do convidado acusa o problema: o tempo roubado continua em
  zero e a PSI e a espera na fila não sobem. Só o atraso de despertar e o
  VirtualSync mostram.
- **Ajuste proposto:** antes de cada rodada, rodar
  `python3 scripts/vm/medir_despertar.py --cpus 0,1,2,3`. Se reprovar,
  desligar e religar a VM e medir de novo. Durante a rodada, manter
  `scripts/vm/amostrar_virtsync.sh` gravando no hospedeiro. Na análise,
  reportar o atraso de despertar ao lado da latência.
- O 1º piloto fica preservado como evidência, e seus números não servem para
  comparar mitigações. O 2º piloto (`data/raw/20261019-020425__piloto__…`)
  rodou numa sessão aprovada.

## Hipótese não confirmada

O driver do VirtualBox mediu frequências de TSC diferentes entre as CPUs do
hospedeiro: 2589,5 MHz nas CPUs 2 e 10, 2597,4 MHz na 8 e 2611,15 MHz nas
demais (`Logs/VBox.log`, linhas `TM: GIP - CPU`). Ele anuncia 2589,5 MHz ao
convidado, que a cada boot marca o TSC como instável por "frequency skew" e
passa a usar o `kvm-clock`. A frequência real é 2611,2 MHz, segundo o
`dmesg` do hospedeiro. Isso acontece igual nas sessões boas e nas ruins, então
não explica sozinho a diferença. Fica registrado para quem for investigar.
