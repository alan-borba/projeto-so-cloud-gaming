# Guia do grupo — 2º Entregável

## 1. O que foi entregue

| Arquivo | O que é |
|---|---|
| `entregavel2.pdf` | documento de duas páginas com os oito itens do enunciado |
| `entregavel2.md` | fonte legível do documento, gerada da configuração |
| `entregavel2.html` | fonte A4 usada para produzir o PDF |
| `../../article-overleaf.zip` | versão introdutória pronta para enviar ao Overleaf |
| `PASSO-A-PASSO-OVERLEAF.md` | roteiro de publicação no projeto do professor |
| `GUIA-DO-GRUPO.md` | este guia de revisão e defesa |

O artigo do ZIP contém título, autores, *Abstract*, *Resumo*, Introdução,
Fundamentação Teórica, Metodologia Experimental e referências. Resultados,
Discussão, Ameaças e Conclusões estão desativados até existir coleta válida.

## 2. O que mudou no repositório

| Arquivo ou grupo | Mudança e motivo |
|---|---|
| `entregaveis/01-definicao/` | passou a refletir o texto efetivamente aprovado; o PDF entregue foi arquivado |
| `docs/checklist-entregaveis.md` | corrigiu o estado do 1º e do 2º entregáveis e registrou decisões |
| `docs/ambiente.md` | atualizou o hospedeiro, corrigiu `sched_schedstats` e confirmou a VM |
| `config/vm.yaml` | tornou a VM e o hospedeiro planejados dados versionados |
| `analysis/gerar_planejamento.py` | gera tabelas, parâmetros e arquitetura sem exigir coleta |
| `analysis/gerar_entregavel2.py` | gera as fontes do documento a partir do desenho |
| `analysis/src/analise/tabelas.py` | passou a usar rótulos legíveis, vírgula decimal, LF e tabelas que cabem na página |
| `article/main.tex` | recebeu título/autores aprovados e chave para a versão introdutória |
| `article/secoes/00-*` | resumo e abstract provisórios, sem inventar resultados |
| `article/secoes/01, 02 e 04` | redação completa da Introdução, Fundamentação e Metodologia |
| `article/referencias.bib` | ficou somente com as 26 fontes citadas e conferidas |
| `article/tabelas/` e `article/figuras/arquitetura.*` | artefatos gerados do planejamento |
| `scripts/empacotar_overleaf.py` | cria um ZIP mínimo, sem os gráficos inválidos do piloto |
| `Makefile` | adicionou `planejamento`, `entregavel2` e `overleaf` |
| `cgserver.c` e driver experimental | calibração única, iterações fixas, descarte de slots atrasados e latência de quadro |
| carga, isolamento e perfis | um cgroup por carga, cota total de 200% e conferência bloqueante dos mecanismos |
| manifesto e análise | registram a partição/VM e tratam a repetição como unidade da latência principal |

## 3. Em que as afirmações se apoiam

### Introdução

- Arquitetura e características de *Cloud Gaming*: Shea et al., Cai et al. e
  GamingAnywhere, pelas chaves no `referencias.bib`.
- Impacto da latência na experiência: Claypool e Claypool, Chen et al. e
  Jarschel et al.
- Interferência em hospedeiros compartilhados: Bubble-Up, CPI2, Heracles e o
  trabalho de Leverich e Kozyrakis.
- Importância da cauda: Dean e Barroso; fontes de cauda no sistema: Li et al.
- RQ e hipóteses: texto aprovado do 1º Entregável, arquivado em
  `entregaveis/01-definicao/entregue/entregavel1.pdf`.

### Fundamentação Teórica

- EEVDF e fila de execução: documentação oficial do kernel, chaves
  `kernel-eevdf` e `kernel-schedstats`.
- `nice`, afinidade e `SCHED_FIFO`: `sched(7)`.
- `cpu.weight`, `cpu.max` e estatísticas: documentação de cgroup v2 e controle
  de banda, Turner et al. e Ugedal e Kumar.
- Trocas de contexto e PSI: `getrusage(2)` e documentação oficial do PSI.
- Definições operacionais de latência, período e prazo: seção de Metodologia e
  `docs/metodologia.md`.

### Metodologia Experimental

- Fatores, repetições, semente, duração e workload:
  `config/experimento.yaml`.
- Hospedeiro, VirtualBox, recursos e partição da VM: `config/vm.yaml`.
- Parâmetros de cada mitigação: `config/perfis/*.yaml` e
  `scripts/lib/isolamento.sh`.
- Servidor, cliente e instrumentação por quadro: `cgserver.c` e `cgclient.c`.
- Carga concorrente: `carga_concorrente.sh`; ferramenta: projeto `stress-ng`.
- Coleta periódica: `scripts/collect/amostrador.sh`.
- Procedimento automatizado: `scripts/executar_experimento.sh`.
- Estatística planejada: `analysis/src/analise/estatistica.py` e as fontes de
  Mann–Whitney e delta de Cliff.
- Tabelas e figura: geradas por `make planejamento`; números não são digitados
  no artigo.

## 4. Decisões e motivos

| Assunto | Decisão | Motivo |
|---|---|---|
| Hospedeiro | notebook do Alan | máquina confirmada pelo grupo |
| Ambiente | VM VirtualBox com Fedora Server | ambiente descartável e privilégios controlados |
| Desenho | 19 configurações × 10 repetições | cobre controle, saturação, sobrecarga e cinco mitigações |
| Métrica principal | latência de quadro | distingue mitigações mesmo quando o laço ancora o tempo de quadro |
| Quadro atrasado | pular períodos vencidos e contar descartes | impede atraso crescente e torna execuções comparáveis |
| RQ/H | texto aprovado, dividido em RQ1/RQ2 e H1/H2 | conserva o escopo aprovado e facilita a análise |
| `cpu.max` | cota agregada da carga, equivalente a metade da partição | compara limitação de capacidade com isolamento espacial |
| `ffmpeg` | trabalho futuro | não foi validado e não aparece no 1º Entregável aprovado |
| Entrega | um PDF e versão introdutória no Overleaf | leitura adotada do enunciado e confirmada pelo grupo |
| Referências | somente fontes conferidas | evita bibliografia inventada ou incompleta |
| IA | não há regra explícita informada | revisar autoria e adequar se o professor orientar depois |

Permanece pendente criar o repositório público e inserir seu endereço antes do
5º Entregável. Também falta o grupo efetuar o upload e rotular a versão no
Overleaf, pois isso exige a conta autenticada.

## 5. O que o professor pode perguntar

**Por que um servidor sintético, e não um jogo real?**  Porque o experimento
precisa manter constante o custo de CPU por quadro. Um jogo mudaria esse custo
com a cena e exigiria GPU; o modelo torna explícito o que está sendo medido.

**Por que usar VM e qual é o custo?**  A VM libera privilégios e torna o
ambiente recriável. O custo é uma segunda camada de escalonamento: o hospedeiro
pode atrasar ou migrar vCPUs sem que o convidado explique tudo. O piloto mede
essa ameaça.

**Por que dez repetições?**  Uma execução não separa tratamento de acaso. Dez
permitem estimar variação entre execuções e aplicar comparações não
paramétricas, sem tornar a rodada maior que uma noite.

**Por que p99, e não apenas média?**  Um jogador percebe os quadros raros e
lentos como engasgos. A média pode continuar próxima do período enquanto a
cauda piora.

**Por que sortear a ordem?**  Para espalhar deriva térmica e temporal entre as
configurações. A semente fixa permite reproduzir a ordem.

**Qual é a diferença entre `cpu.max` e `cpu.weight`?**  `cpu.max` é uma cota
absoluta por período e pode estrangular o grupo. `cpu.weight` só muda a parcela
relativa quando há disputa; não reserva CPU nem impede preempção.

**O que é espera na fila e como é medida?**  É o tempo em que o processo está
pronto, mas ainda sem CPU. O segundo campo de `/proc/<pid>/schedstat` acumula
essa espera; o servidor lê a diferença em cada quadro.

**O que mudou em relação ao 1º Entregável?**  O escopo aprovado foi mantido. O
2º transforma a proposta em desenho executável: define VM, fatores, workloads,
métricas, ferramentas, repetições, procedimento e análise antes da coleta.

**Por que o tempo de quadro não é a métrica principal?**  O laço usa uma grade
absoluta; enquanto há folga, os quadros começam separados pelo mesmo período.
A latência entre liberação e conclusão varia antes que o intervalo entre
quadros varie.

**E se H2 estiver errada?**  Hipóteses podem ser refutadas. O peso extremo pode
se aproximar do isolamento; o resultado deve ser relatado como vier, usando a
espera na fila para explicar a diferença ou o empate.

## 6. Estado do código experimental

A Fase 1 foi implementada no desenho versão 2. O código agora calibra uma vez
antes da rodada, fixa as iterações em todas as repetições, mantém a carga em um
único cgroup, aplica `cpu.max` total de 200%, pula e contabiliza slots vencidos,
interrompe configurações cuja mitigação não foi confirmada e mantém driver,
cliente e coletores nas vCPUs 4–5. Manifestos registram a partição e a
virtualização; a análise usa latência de quadro como resposta principal e
preserva tempo entre quadros como métrica complementar.

Passaram localmente: lint de Python, sintaxe de todos os scripts Bash,
compilação cruzada dos dois programas C para Linux, geração do plano e dos
documentos, análise completa sobre o piloto legado e compilação limpa do ZIP do
Overleaf. Ainda precisam ser executados dentro da VM: `make setup`,
`make verificar`, `make simular` e o piloto curto de `cpu_max`, pois cgroup v2,
systemd e a progressão de `/proc/<pid>/schedstat` não podem ser validados no
Windows. Nenhum dado definitivo deve ser coletado antes desses testes.

## 7. Próximos passos para o 3º Entregável

1. Criar a VM conforme `config/vm.yaml`.
2. Instalar dependências e restaurar permissões de execução dos scripts.
3. Rodar `make capacidades` e validar cgroup v2, PSI, `schedstat`, afinidade,
   `SCHED_FIFO` e tempo roubado.
4. Confirmar que o baseline é estável e testar interferência proposital do
   hospedeiro.
5. Executar o novo piloto, verificar calibração e cgroups nos arquivos brutos.
6. Rodar `make analisar` e apresentar pelo menos um gráfico de latência de
   quadro, sem reutilizar números do piloto de 08/09/2026.

## 8. Como reproduzir

Para gerar o planejamento e os documentos em qualquer máquina com `uv`:

```bash
uv sync --extra dev
make planejamento
make entregavel2
make overleaf
cd article && tectonic main.tex
```

Para executar o experimento, dentro da VM Linux:

```bash
make setup
make verificar
make capacidades
make plano
make simular
make piloto
make analisar
```

Antes da coleta definitiva, fixe o hospedeiro conforme `docs/ambiente.md` e,
ao final, restaure-o. O PDF oficial do artigo é sempre conferido no Overleaf
com pdfLaTeX.
