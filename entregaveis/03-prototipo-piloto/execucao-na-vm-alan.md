# Execução do 3º Entregável na VM — notebook do Alan, 18 e 19/10/2026

Relatório da execução feita a partir do bundle do Carlos (`main` em
`6eb00ac`), seguindo `docs/tarefas-do-alan-para-concluir-entregavel-3.md`.
Os números deste arquivo foram lidos dos dados brutos por script. No LaTeX,
eles continuam vindo dos arquivos gerados, nunca daqui.

## Resumo

| Etapa | Resultado |
|---|---|
| 2. Preparar e validar a VM | PASSOU, com 2 correções de compatibilidade com a VM |
| 3. Testes de aceite | PASSOU na 3ª tentativa: as duas primeiras revelaram 3 defeitos da Fase 1, já corrigidos |
| 4. Piloto completo | **dois pilotos**, cada um com 57/57 execuções `ok`: o 1º rodou numa sessão defeituosa do VirtualBox e fica como evidência; o **2º é o válido** |
| 5. Análise | `make analisar` no 2º piloto; as 16 perguntas respondidas abaixo |
| 6. Devolução | commits na `main` da VM e `entregavel3-retorno.bundle` |

Rodada válida: **`data/raw/20261019-020425__piloto__g8885ce9__c9f9db5a7`**.

## Ambiente

- Hospedeiro: notebook do Alan, i5-13450HX, Fedora 43, kernel 7.2.7,
  VirtualBox 7.2.14. Governador `performance` e turbo desligado
  (`fixar_host.sh` às 01:00:47). Na tomada, sem uso interativo e com o
  navegador fechado.
- VM `projeto-so-fedora43`: 6 vCPUs, 4 GiB, kernel 7.2.11. O processo da VM
  ficou preso às CPUs 0,2,4,6,8,10 do hospedeiro, um irmão SMT por núcleo P.
- Partição do convidado: servidor nas vCPUs 0-1, carga isolada em 2-3,
  driver, cliente e coletores em 4-5.
- Código dos pilotos: `8885ce9` (`6eb00ac` mais os commits listados abaixo).

## Alterações no código (cada uma num commit próprio)

| Commit | Arquivo | O que e por quê |
|---|---|---|
| `340d72e` | 21 scripts | só o bit de execução, que se perdeu no Windows; nenhum conteúdo mudou |
| `cd100c1` | `scripts/setup/verificar_ambiente.sh` | sem sensor de temperatura (caso da VM), o laço terminava com status 1 e, sob `set -e`, derrubava o verificador; o driver não deixaria o piloto começar |
| `9271d47` | `scripts/env/capturar_manifesto.sh` | sem cpufreq, o `lscpu` devolve MAXMHZ vazio e a topologia virava JSON inválido; o `jq` falhava e **toda rodada morria antes da primeira medição** |
| `b060034` | `scripts/lib/isolamento.sh` | o `systemd-run` do systemd 258 expande variáveis no comando mesmo com `--scope`: `$$` virava `$` e `${pids[@]}` virava vazio. O PID do coordenador da carga e o do servidor no `cpu_weight` não eram registrados, e **`cpu_max` e `cpu_weight` nunca mediam**. Agora passa `--expand-environment=no` quando a opção existe |
| `2e0c904` | `scripts/executar_experimento.sh` | quando a carga não subia, o driver saía sem chamar `parar`. Os workers ficavam órfãos na partição e **contaminavam as execuções e a calibração seguintes** (vimos a calibração cair de 32 para 20 iterações), e a nova tentativa falhava por causa do pidfile que sobrava |
| `8885ce9` | `scripts/workload/carga_concorrente.sh` | cosmético: `grep -c … \|\| echo 0` imprimia "0" duas vezes e gerava um erro de aritmética no log |

Arquivos novos, sem alterar nenhum existente:

- `scripts/vm/medir_despertar.py`: porteiro de temporização da VM, ver P1;
- `scripts/vm/amostrar_virtsync.sh`: monitora o relógio dos timers da VM pelo hospedeiro;
- `analysis/atraso_despertar.py`: separa o atraso de cada quadro em despertar tardio, fila e trabalho; mede a entrega no prazo contando os descartados;
- `data/diagnostico-timers-vm/20261019-notebook-alan/`: a investigação, com um `LEIA-ME.md` próprio.

## Etapa 2 — preparação e validação

`make setup` sem avisos. `validar_convidado.sh --rotulo vm-alan-e3` deu 10 de
10 itens críticos (`data/validacao-vm/20261018-235608__vm-alan-e3`). A cota
`cpu.max` entregou 2,07 CPUs e o peso 10000:1 deu 100 % ao servidor.
`make capacidades` saiu todo `sim`. `make verificar` passou com 5 avisos
esperados: ffmpeg ausente, sem governador e sem interface de turbo dentro da
VM, sem sensor de temperatura e o aviso de virtualização. `make plano` deu 19
configurações e 57 execuções. `make simular` mostrou a carga num único grupo,
CPUWeight 10000/1, CPUQuota 200 %, `chrt -f 20` e o isolamento 0,1 / 2,3.

## Etapa 3 — testes de aceite

- **Tentativa 1** (`data/raw/20261019-010139` a `010143`): as 5 rodadas
  morreram no manifesto inicial, por causa do defeito de `9271d47`.
- **Tentativa 2** (`data/raw/20261019-010337`, `010413` e `010452`): `cpu_max` e
  `cpu_weight` falharam nas 3 repetições, por causa de `b060034`. Os workers
  órfãos (`2e0c904`) continuaram rodando durante `prioridade`, que foi
  interrompido. Tudo foi preservado.
- **Tentativa 3** (`data/raw/20261019-010731` a `011331`, commit `8885ce9`):
  15 de 15 `ok`.

| # | Critério | Evidência | Resultado |
|---|---|---|---|
| 1 | Calibração única | um `calibracao.json` por rodada; as repetições e o cabeçalho de cada `quadros.csv` usam o mesmo par | PASSOU, com AVISO: o par muda entre rodadas (P5) |
| 2 | Trabalho constante | render+encode com mediana de 9,6 a 10,0 ms de parede nas rodadas com o par 32/4; CPU por quadro com mediana de 9,0 a 9,1 ms na rodada `cpu_max`, calibrada com 32/3 | PASSOU, com AVISO: `exec_cpu_us` por quadro é serrilhado (P4) |
| 3 | `cpu.max` agregado | `carga: afinidade=0-3;cpu.max=200000 100000`; teste manual com o coordenador e os 4 workers no mesmo escopo | PASSOU |
| 4 | Estrangulamento | soma dos deltas do `cgroup.csv`: 97 a 100 % dos períodos estrangulados, de 1,82 a 2,02 CPUs entregues | PASSOU |
| 5 | Descarte no nível 8 | de 970 a 1015 quadros descartados por repetição; o início de cada quadro é reancorado na grade, sem atraso que cresça | PASSOU |
| 6 | Mitigação conferida | `mitigacao_conferida` nas 15 `execucao.json` | PASSOU |
| 7 | Instrumentação separada | instantâneo durante `cpu_weight`: driver, amostrador e `cgclient` com afinidade 4,5; servidor e workers em 0-3; no isolamento, servidor em 0-1 e carga em 2-3 | PASSOU |
| 8 | Prioridade | `politica=SCHED_FIFO;prioridade=20` no servidor e `nice=19` na carga | PASSOU |
| 9 | Pesos | `cpu.weight=10000` no servidor e `cpu.weight=1` na carga | PASSOU |
| 10 | Ordem de largada | em todas as repetições, a carga sobe antes do servidor | PASSOU |

## Etapa 4 — os dois pilotos

| | 1º piloto | 2º piloto (válido) |
|---|---|---|
| Rodada | `20261019-011838__piloto__g8885ce9__c9f9db5a7` | `20261019-020425__piloto__g8885ce9__c9f9db5a7` |
| Início e fim (relógio da VM) | 01:18:38 a 01:48:26 | 02:04:25 a 02:33:44 |
| Duração | 29m47s | 29m19s |
| Execuções | 57, todas `ok`, nenhuma nova tentativa | 57, todas `ok` |
| Tamanho | 7,6 MiB, mais as figuras em `analise/` | 8,5 MiB |
| Log | `~/piloto.log` na VM e `execucao.log` na rodada | `~/piloto2.log` e `execucao.log` |
| Sessão do VirtualBox | defeituosa (P1) | aprovada no porteiro; o VirtualSync ficou abaixo de 1 ms nas 122 amostras |

**Por que existem dois pilotos.** No 1º, até o baseline sem carga perdeu cerca
de um quarto dos prazos, enquanto a validação de 18/10 perdia 0,02 %. A
investigação está em `data/diagnostico-timers-vm/20261019-notebook-alan/LEIA-ME.md`.
Os timers do convidado chegavam com dezenas a centenas de ms de atraso
porque o VirtualSync do VirtualBox estava atrasado, e nada dentro do
convidado acusava. Desligamos e religamos a VM, aprovamos a sessão nova com
o cgserver sozinho (0 prazos perdidos, despertar com p99 de 1,06 ms) e
repetimos o piloto. O 1º fica preservado com sua análise em
`data/raw/20261019-011838…/analise/`. Os números dele **não servem para
comparar mitigações**.

## Etapa 5 — as 16 perguntas (2º piloto)

As tabelas completas estão em `relatorio.md`, `despertar-por-configuracao.csv`
e `despertar-por-execucao.csv`, dentro da rodada.

1. **As 57 terminaram em `ok`?** Sim, 57 de 57, sem novas tentativas.
2. **A calibração foi única?** Sim. Um `calibracao.json` (render 32, encode
   4) e o mesmo par no cabeçalho dos 57 `quadros.csv` e nas 57 `execucao.json`.
3. **O trabalho por quadro ficou constante?** Sim, dentro de cerca de 5 %:
   a CPU média por quadro ficou entre 9,58 e 10,10 ms nas 57 execuções. Ela
   fica cerca de 4 % menor sob contenção do que no baseline; a hipótese é o
   custo de sair do HLT, que só existe quando a vCPU fica ociosa. Não foi
   investigado.
4. **O baseline foi estável?** Sim. O p99 das 3 repetições ficou em 11,26,
   10,93 e 11,09 ms (CV de 1,2 %), sem nenhum prazo perdido.
5. **A contenção 4 sem mitigação teve efeito mensurável?** Sim, e grande. A
   latência média foi de 10,37 para 18,69 ms e 99,9 % dos quadros perderam o
   prazo. Cada quadro leva cerca de 18 ms de parede: 9,7 ms de CPU, 9 ms de
   espera na fila e 4 preempções. O servidor perde o prazo por cerca de 2 ms
   e descarta o slot seguinte: cerca de 600 de 1200 slots entregues por
   repetição (30 fps efetivos).
6. **O nível 2 ficou perto do baseline?** Sim, em todas as mitigações, com 0
   prazos perdidos e média entre 10,21 e 10,34 ms. Com 2 workers em 4 vCPUs
   sobra CPU, então o nível 2 não discrimina as mitigações.
7. **O nível 8 teve descarte e latência limitada?** Sim. Sem mitigação, de
   596 a 601 quadros medidos e de 600 a 604 descartados por repetição, com p99
   de 20,82 a 33,95 ms e sem crescimento ao longo da execução. A repetição 3 se
   comportou como o nível 4 (P6).
8. **Todas as mitigações foram conferidas?** Sim, `mitigacao_conferida`
   presente e correto nas 57.
9. **A prioridade usou `SCHED_FIFO`?** Sim, nas 9 execuções:
   `politica=SCHED_FIFO;prioridade=20`.
10. **A espera na fila acompanhou a latência?** Sim. Sem mitigação, a espera
    média foi de 0,000 ms no baseline para 9,07 ms por quadro no nível 4 e
    15,88 ms no nível 8, acompanhando o aumento da latência média (+8,3 e
    +15,1 ms). Nas mitigações eficazes, a espera ficou abaixo de 0,2 ms.
11. **O tempo roubado ficou em zero?** Sim, máximo de 0,0 % nas 57. Como já
    se sabia, isso não prova ausência de interferência: no VirtualBox ela é
    invisível ao convidado (P1).
12. **Duração real:** 29m19s, contra 31,4 min estimados.
13. **Espaço em disco:** 8,5 MiB.
14. **`cpu.weight` e isolamento nos níveis 4 e 8:**
    - isolamento: 0 prazos perdidos e p99 por volta de 11 ms, igual ao baseline;
    - `cpu.weight`: 0 a 0,1 % perdidos, p99 de 12,4 a 12,6 ms e espera
      residual de 0,10 a 0,19 ms por quadro. Na prática, o peso 10000:1 age
      quase como prioridade estrita, como a validação tinha indicado;
    - `prioridade` (SCHED_FIFO): 0 perdidos e p99 de 10,2 a 11,0 ms;
    - `afinidade` sozinha não ajuda: ficou igual a "sem mitigação", como
      esperado, porque a carga continua livre na partição.
15. **A carga limitada por `cpu.max` usou a cota?** Sim, 2,00 CPUs em todas
    as repetições dos níveis 4 e 8, com 100 % dos períodos estrangulados. Mesmo
    assim, `cpu.max` foi a mitigação mais fraca: 5,9 a 10,0 % de prazos
    perdidos no nível 4 e 0,6 a 3,8 % no nível 8 (P7).
16. **A CPU por quadro indica interferência do hospedeiro?** Não no 2º
    piloto: ficou entre 9,58 e 10,10 ms, sem a inflação vista na validação
    com o hospedeiro ocupado. No 1º piloto, a interferência existiu, mas não
    apareceu na CPU por quadro e sim no despertar tardio (P1). Por isso a
    CPU por quadro sozinha não basta como sentinela.

## Problemas metodológicos e ajustes propostos

- **P1. A sessão do VirtualBox pode sair com timers atrasados (crítico).**
  O estado varia a cada inicialização do processo da VM (3 de 5 saíram
  ruins) e não se corrige reiniciando só o convidado. Na sessão ruim, o
  servidor acorda com até centenas de ms de atraso, sem tempo roubado, sem
  fila e sem PSI. *Ajuste:* rodar `scripts/vm/medir_despertar.py` como
  porteiro antes de cada rodada (p99 < 2 ms em todas as vCPUs da partição),
  manter `scripts/vm/amostrar_virtsync.sh` gravando durante a coleta e
  reportar o atraso de despertar na análise. Integrar o porteiro ao
  `verificar_ambiente.sh` é a próxima mudança de código.
- **P2. Três defeitos só apareciam em Linux real** (`b060034`, `2e0c904`,
  `9271d47`). O `--simular` não executa nada e não os pegava. *Ajuste:*
  manter os testes de aceite como etapa obrigatória antes de qualquer
  coleta.
- **P3. "Prazos perdidos" ignora os descartados.** No nível 4 sem
  mitigação, 99,9 % dos quadros medidos perderam o prazo, mas o jogador
  recebeu só metade dos slots. E as percentis de latência saem só dos quadros
  que existiram. *Ajuste:* usar `entregues_no_prazo_pct` (slots entregues no
  prazo sobre slots totais) como métrica principal, ao lado da latência. A
  "melhor mitigação" do `relatorio.md` escolhe pelo menor p99 e chega a
  escrever "recuperando 104 %"; ela deveria considerar a entrega.
- **P4. `exec_cpu_us` por quadro é serrilhado.** A soma de CPU do kernel só
  é atualizada em ticks e trocas de contexto, então um quadro chega a
  registrar 0,4 ms e o seguinte 18 ms. *Ajuste:* usar a média da CPU por
  execução, ou o tempo de parede de render+encode por quadro.
- **P5. A calibração é grossa e varia entre rodadas.** Cada iteração do
  encode vale cerca de 0,95 ms; vimos os pares 32/3 e 32/4 entre rodadas
  (8,9 contra 10 ms de trabalho). *Ajuste:* na coleta definitiva, fixar as
  iterações no `config/experimento.yaml`, calibradas uma vez e registradas,
  para comparar rodadas de dias diferentes. Decisão do grupo.
- **P6. Bimodalidade no nível 8.** Sem mitigação, duas repetições ficaram
  com latência média de cerca de 28,8 ms e uma com 18,9 ms, perto do nível
  4. Com afinidade, as médias foram 22,9, 28,8 e 18,8 ms. A hipótese é o balanceamento de carga deixar o servidor
  numa fila com 1 ou 2 workers; o `processo.csv` registra a CPU de cada
  amostra para conferir. *Ajuste:* mais repetições na coleta definitiva e
  registrar a CPU do servidor junto com os resultados.
- **P7. `cpu.max` foi a mitigação mais fraca, e o nível 8 foi melhor que o
  4.** Com período de 100 ms, a carga gasta a cota de 200 ms no começo de
  cada período, com as 4 vCPUs ocupadas, e só então é estrangulada. A
  disputa com o servidor se concentra nesse trecho. Isso explica os prazos
  perdidos, mas não por que o nível 8 (0,6 a 3,8 %) perdeu menos que o 4
  (5,9 a 10,0 %). *Ajuste:* cruzar os prazos perdidos com a fase do
  período de `cpu.max` e testar um período menor (por exemplo,
  `cpu.max 20000 10000`). É uma configuração nova, então é decisão do grupo.
- **P8. O ambiente do relatório descreve a VM, não o hospedeiro.** O
  rodapé das figuras diz "governor indisponível | turbo on", e a seção de
  estabilidade mostra temperatura e frequência 0,0. Dentro da VM não há
  essas interfaces. *Ajuste:* registrar o estado do hospedeiro na rodada
  (como faz `validar_vm.sh` em `hospedeiro.json`) e mostrá-lo, ou dizer
  "indisponível".
- **P9. `arvore_suja` é sempre verdadeiro.** O driver cria o diretório da
  rodada antes de olhar o `git status`, então o aviso aparece sempre e o
  campo do manifesto não informa nada. *Ajuste:* conferir antes de criar o
  diretório ou ignorar `data/raw` na conferência.
- **P10. Detalhes das figuras.** Ponto decimal em vez de vírgula, e rótulos
  sobrepostos no gráfico de prazos perdidos. Corrigir antes de usar no
  artigo.
- **P11. O VirtualBox mede errado a frequência do TSC.** Anuncia 2589,5 MHz
  para um TSC real de 2611,2 MHz, e o convidado marca o TSC como instável a
  cada boot. Não explicou a diferença entre sessões boas e ruins, mas fica
  registrado como ameaça.

## Arquivos gerados pela análise

`make analisar` no 2º piloto regenerou `analysis/figuras/`,
`analysis/tabelas/` e as cópias em `article/figuras/` e `article/tabelas/`.
Isso substituiu as versões antigas, vindas do piloto de 08/09, que não deviam
ser citadas. As figuras do 1º piloto ficaram só dentro da rodada dele.
`article/` também recebeu `validacao-vm-*`, regeneradas dentro da VM a partir
dos mesmos dados de 18/10; as tabelas são idênticas às do `overleaf-e3`.

## O que falta (Carlos)

1. Importar o bundle: `git fetch entregavel3-retorno.bundle main` e depois
   `git merge --ff-only FETCH_HEAD`.
2. Preencher os `\pendente{…}` da Parte I com a rodada válida. Explicar os
   dois pilotos: o problema P1 é o achado metodológico principal deste marco.
3. Gerar as macros dos números citados a partir dos CSVs. Nada à mão.
4. Revisar as figuras (P8, P10) antes de ir para o Overleaf.
5. Levar ao grupo as decisões de P5 e P7 para a coleta definitiva.
