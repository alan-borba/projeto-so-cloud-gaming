# Teste da VM importada do .ova — 18/10/2026, 16:13–16:18

Depois de exportar a VM em `vm-projeto-so-fedora43.ova`, a mesma imagem foi
importada com outro nome (`projeto-so-teste-importacao`) para conferir o
caminho que o Carlos vai seguir: login só com senha, repositório levado por
`git bundle`, `make setup`, `validar_convidado.sh` e `make capacidades`. Tudo
funcionou; `make capacidades` deu `sim` nos seis mecanismos.

O item da cota de `cpu.max` chamou atenção. A cota estava sempre aplicada
(`200000 100000`, todos os processos num grupo, estrangulamento crescendo),
mas o uso efetivo do grupo, que deveria ser 2 CPUs, variou entre execuções
seguidas:

| Processo da VM | Uso efetivo (CPUs) | Arquivos |
|---|---|---|
| sem afinidade, lançado pelo VirtualBox | 1,56; 2,04; 0,72; 1,69; 1,05; 2,00; 0,79 | não preservados: ficaram em `/tmp` do convidado, que é apagado no boot |
| com afinidade `0,2,4,6,8,10`, lançado por `taskset` | 1,29; 2,03; 1,99; 2,00; 0,97 | `t-com-1.json` a `t-com-5.json` |

Os valores sem afinidade foram lidos na saída do script durante a sessão e
estão transcritos aqui. Na VM original, com o hospedeiro parado, o mesmo item
deu 2,02 a 2,03 CPUs em quatro execuções (`../validacao/validacao.json` e o
log da sessão). Por causa desse teste, `validar_convidado.sh` passou a separar
"cota aplicada" (crítico) de "cota entregue por inteiro" (registro).
