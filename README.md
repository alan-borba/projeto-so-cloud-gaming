# Contenção de CPU em servidores de Cloud Gaming

Projeto final da disciplina de Sistemas Operacionais, curso de Bacharelado em
Engenharia de Software, IFPB João Pessoa, turma 2026.2.

Investigação experimental sobre como aplicações concorrentes degradam o
desempenho de um servidor de Cloud Gaming, e sobre quais mecanismos do
Sistema Operacional conseguem restaurá-lo.

O experimento segue o encadeamento exigido pelo roteiro:

```
servidor sozinho          ->  servidor + carga concorrente  ->  servidor + carga + isolamento
     (baseline)                     (perturbação)                      (mitigação)
```

A pergunta não é qual configuração é mais rápida, e sim **por que** a
degradação acontece. Por isso cada quadro renderizado carrega, além do tempo
de quadro, o tempo que o processo passou esperando na fila de execução do
escalonador, o número de preempções involuntárias que sofreu e a CPU em que
terminou. São essas colunas que ligam contenção de CPU a latência percebida
pelo jogador.

---

## Sumário

- [O artigo final e os dados](#o-artigo-final-e-os-dados)
- [Estrutura do repositório](#estrutura-do-repositório)
- [Reproduzir só a análise, sem VM](#reproduzir-só-a-análise-sem-vm)
- [Requisitos](#requisitos)
- [Preparação do ambiente](#preparação-do-ambiente)
- [Executando os experimentos](#executando-os-experimentos)
- [Coleta na máquina virtual](#coleta-na-máquina-virtual)
- [Análise e gráficos](#análise-e-gráficos)
- [O artigo](#o-artigo)
- [Reprodutibilidade](#reprodutibilidade)
- [Licença](#licença)

---

## O artigo final e os dados

O artigo final (5º Entregável) está em
[`entregaveis/05-artigo-final/`](entregaveis/05-artigo-final/), em PDF, e o
código-fonte LaTeX em [`article/`](article/). Todo número, tabela e figura do
artigo é gerado a partir das rodadas abaixo, que estão no repositório com os
CSVs por quadro (do aceite do 4º Entregável, só os resumos, que são o que a
análise usa):

| Rodada | Papel no artigo |
|---|---|
| `data/validacao-vm/20261110-210730__vm-e4` | validação do convidado antes da coleta definitiva |
| `data/raw/20261110-210856__aceite-e4__ge28b397__cca3190a3` | teste de aceite do 4º Entregável (18 execuções curtas) |
| `data/raw/20261110-212011__definitiva__g5661a1b__c2b626895` | **coleta definitiva**: 19 configurações × 10 repetições |
| `data/validacao-vm/20261111-escalonador-pos-coleta` | fatia do escalonador lida no convidado |
| `data/raw/20261208-011521__aceite-e5__gcb9d72b__c62a0010b` | aceite do teste complementar (5 execuções curtas) |
| `data/raw/20261208-011949__complementar-cota__gcb9d72b__c71d64132` | **teste complementar da cota**: 5 configurações × 10 repetições |
| `data/validacao-vm/20261208-fatia-banda` | fatia do controle de banda lida no convidado |

As rodadas anteriores (`2026-09` e `2026-10`) são do piloto e dos aceites do 3º
Entregável e ficam só com os metadados; o artigo não usa seus números. Nas
rodadas até 11/11/2026, o commit citado no identificador (`g<hash>`) é o do
histórico antes da limpeza daquele dia; a correspondência com os commits atuais
está em `data/raw/CORRESPONDENCIA-COMMITS.md`. As rodadas de 08/12/2026 citam
commits do histórico atual.

---

## Estrutura do repositório

```
projeto-so/
├── config/         desenho experimental e perfis de mitigação
├── scripts/        preparação do host, workload, coleta e driver
│   ├── lib/        biblioteca comum e mecanismos de isolamento
│   ├── setup/      instalação de dependências e verificação do ambiente
│   ├── env/        manifesto do ambiente, fixação e restauração do host
│   ├── workload/   servidor e cliente de Cloud Gaming, carga concorrente
│   └── collect/    amostrador de métricas de sistema, processo e cgroup
├── data/
│   ├── raw/        saída bruta de cada rodada (CSVs das rodadas do artigo versionados)
│   └── processed/  tabelas tidy derivadas, pequenas e versionadas
├── analysis/       estatística, gráficos e tabelas em LaTeX
├── article/        artigo no formato SBC
├── entregaveis/    os cinco entregáveis da disciplina
└── docs/           ambiente, metodologia e decisões de projeto
```

## Reproduzir só a análise, sem VM

Todos os números, tabelas e figuras de resultados do artigo saem dos dados
versionados, sem precisar repetir a coleta. Basta Linux ou macOS com `git` e
[`uv`](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/alan-borba/projeto-so-cloud-gaming.git
cd projeto-so-cloud-gaming
uv sync --frozen        # ambiente Python com as versões travadas em uv.lock
make resultados         # gerar_resultados.py e gerar_complementar.py
git status --short      # nada muda: as saídas são idênticas às versionadas
```

`make resultados` regrava `article/tabelas/resultados-*.tex`,
`article/tabelas/complementar-*.tex` e as figuras `article/figuras/resultados-*.pdf`,
além dos CSVs intermediários em `data/processed/`. Ali também fica a figura do
teste complementar (`complementar-cota.pdf`, a distribuição acumulada da
latência com as duas cotas), que ficou fora do artigo por espaço.
Como a semente do *bootstrap* é fixa e os PDFs são gravados sem data de criação,
um `git status` limpo depois do comando confirma a reprodução. Para compilar o
artigo localmente sem o TeX Live, use o [Tectonic](https://tectonic-typesetting.github.io):
`cd article && tectonic main.tex`.

## Requisitos

Linux com **cgroup v2**, **systemd** e kernel com **PSI** habilitado. O
projeto foi desenvolvido em Fedora 43; a coleta definitiva usou o kernel
7.2.11 no convidado e 7.2.15 no hospedeiro, e o teste complementar, o mesmo
convidado com o hospedeiro já no 7.3.6.

| Ferramenta | Papel | Obrigatória |
|---|---|---|
| gcc, make | compilar o servidor e o cliente | sim |
| bash 5+, jq | driver, manifesto do ambiente | sim |
| uv | ambiente Python da análise | sim |
| stress-ng | carga concorrente | não, há um motor de reserva |
| sysstat, perf | métricas complementares | não |
| ffmpeg | variante realista do workload | não |

Instale tudo com:

```bash
scripts/setup/instalar_dependencias.sh
```

## Preparação do ambiente

```bash
make setup        # compila o workload e sincroniza o ambiente Python
make verificar    # confere o host e diz o que impede uma coleta válida
```

O verificador é um porteiro, não um relatório: ele recusa a coleta quando o
ambiente não está em condições de produzir dados confiáveis. Ele checa espaço
em disco, governor de frequência, estado do turbo, temperatura, ruído de fundo
e a disponibilidade de cada mecanismo de mitigação.

Antes da coleta definitiva, fixe o host:

```bash
sudo -E scripts/env/fixar_host.sh      # governor, turbo, contadores, page cache
# ... execute os experimentos ...
sudo -E scripts/env/restaurar_host.sh  # devolve a máquina ao estado original
```

Isso é obrigatório, não opcional. Com o governor em `powersave` e o turbo
ligado, a frequência da CPU varia com a temperatura, e a variação medida no
tempo de quadro seria de frequência, não de contenção.

## Executando os experimentos

```bash
make piloto       # desenho curto, poucos minutos, para validar a cadeia inteira
make experimento  # desenho definitivo de config/experimento.yaml
```

Cada execução cria `data/raw/<run_id>/`, onde `run_id` combina data, rótulo,
commit do git e hash do arquivo de configuração. Dentro dele:

```
data/raw/<run_id>/
├── manifesto-inicial.json     estado do ambiente antes da rodada
├── manifesto-final.json       estado depois; a diferença denuncia deriva
├── plano.tsv                  todas as execuções na ordem sorteada
├── execucao.log               log completo do driver
├── resumo.csv                 uma linha por execução, com o estado final
└── <config>/rep<N>/
    ├── quadros.csv            uma linha por quadro renderizado
    ├── entrega.csv            latência e perdas no lado do cliente
    ├── sistema.csv            CPU, PSI, temperatura, frequência
    ├── processo.csv           tempo em CPU e espera na runqueue do servidor
    ├── cgroup.csv             uso e estrangulamento do cgroup, quando houver
    └── execucao.json          parâmetros exatos daquela execução
```

Para rodar uma única configuração, útil ao depurar:

```bash
scripts/executar_experimento.sh --config config/piloto.yaml \
                                --apenas contencao=4,mitigacao=isolamento
```

## Coleta na máquina virtual

A coleta definitiva (4º Entregável) e o teste complementar da cota (5º) rodaram
dentro da VM `projeto-so-fedora43` (VirtualBox 7.2, convidado Fedora 43 Cloud
Base, 6 vCPUs e 4 GiB), com o processo da VM restrito a um irmão SMT de cada
núcleo de desempenho. A VM é recriável do zero, a partir da imagem oficial,
conferida por soma e assinatura:

```bash
scripts/vm/vm.sh criar         # baixa a imagem, cria a VM e espera o cloud-init
scripts/vm/vm.sh provisionar   # dependências, repositório e workload no convidado
scripts/vm/validar_vm.sh       # validação do convidado (tempo roubado, timers, mecanismos)
```

Os parâmetros da VM estão em `config/vm.yaml` e no topo de `scripts/vm/vm.sh`.
As CPUs do hospedeiro reservadas à VM são detectadas sozinhas (um irmão SMT de
cada núcleo de desempenho) e podem ser trocadas por `CPUS_HOSPEDEIRO=...`.
Depois, a coleta, do hospedeiro, na raiz do repositório:

```bash
sudo -E scripts/env/fixar_host.sh             # governador performance, turbo desligado
scripts/vm/vm.sh iniciar                      # liga a VM já com a afinidade definida
scripts/vm/vm.sh sincronizar                  # leva os commits daqui ao repositório da VM

# testes de aceite (rodada curta) e conferência dos critérios
scripts/vm/coleta.sh --config config/piloto.yaml --rotulo aceite \
  --apenas "contencao=0;contencao=4,mitigacao=cpu_max;contencao=4,mitigacao=cpu_weight;contencao=4,mitigacao=prioridade;contencao=4,mitigacao=isolamento;contencao=8,mitigacao=nenhuma"
.venv/bin/python analysis/conferir_aceite.py data/raw/<RUN_ID_DO_ACEITE>

# coleta definitiva: 190 execuções, cerca de 5 h
scripts/vm/coleta.sh --config config/experimento.yaml --rotulo definitiva

# teste complementar da cota (5º Entregável): aceite curto e 50 execuções, cerca de 80 min
scripts/vm/coleta.sh --config config/complementar-cota-aceite.yaml --rotulo aceite-e5
scripts/vm/coleta.sh --config config/complementar-cota.yaml --rotulo complementar-cota

sudo -E scripts/env/restaurar_host.sh
```

Pergunta, previsões e critério do teste complementar foram registrados antes da
coleta em [`docs/complementar-cota.md`](docs/complementar-cota.md).

`coleta.sh` aplica o porteiro de temporização (atraso de despertar com p99
abaixo de 2 ms nas vCPUs da partição, religando a VM se preciso), confere que a
VM está no mesmo commit, registra o hospedeiro durante a rodada
(`scripts/vm/amostrar_hospedeiro.sh`), roda o driver num `tmux` da VM e traz a
rodada para `data/raw/<RUN_ID>/`, com os registros do hospedeiro em
`hospedeiro/`. O hospedeiro deve ficar sem outras tarefas durante a coleta.
Algumas inicializações do VirtualBox saem com os *timers* do convidado
atrasados; o porteiro detecta e religa a VM, e por isso ele pode precisar de
várias tentativas (no aceite de 08/12/2026, foram cinco).

## Análise e gráficos

```bash
make analisar                       # usa a execução mais recente
make analisar RUN=<run_id>          # ou uma execução específica
```

Produz, em `analysis/figuras/` e `analysis/tabelas/`:

- distribuição acumulada da latência de quadro por configuração;
- comparação de média, p95 e p99 com intervalo de confiança;
- série temporal com as janelas de perturbação marcadas;
- espera na runqueue e preempções involuntárias por configuração;
- tabelas em LaTeX prontas para `\input{}` no artigo.

Esse relatório é exploratório. As tabelas, figuras e macros usadas no artigo
vêm de `analysis/gerar_resultados.py`, que implementa o plano de análise
fixado antes da coleta (IC por bootstrap, Mann–Whitney, delta de Cliff, Holm e
os critérios das hipóteses), e de `analysis/gerar_complementar.py`, que faz o
mesmo para o teste complementar da cota. `make resultados` roda os dois com as
rodadas do artigo; o primeiro, sozinho, é:

```bash
.venv/bin/python analysis/gerar_resultados.py \
  data/raw/20261110-212011__definitiva__g5661a1b__c2b626895 \
  --aceite data/raw/20261110-210856__aceite-e4__ge28b397__cca3190a3 \
  --validacao data/validacao-vm/20261110-210730__vm-e4 \
  --escalonador data/validacao-vm/20261111-escalonador-pos-coleta/escalonador.txt
```

Ele grava `article/tabelas/resultados-*.tex`, `article/figuras/resultados-*.pdf`
e os CSVs intermediários em `data/processed/<RUN_ID>/`, de modo que o artigo
nunca contenha número digitado à mão. Se a coleta for completada por uma
segunda rodada, basta passar as duas: a análise fica com a execução válida mais
recente de cada repetição. Por isso o teste complementar tem gerador próprio:
passado junto, ele trocaria as repetições da cota da coleta definitiva pelas
da sessão nova. Para levar o artigo ao Overleaf,
`python3 scripts/empacotar_overleaf.py` gera `article-overleaf.zip` com os
arquivos que o `main.tex` usa.

## O artigo

O artigo é escrito no **Overleaf**, no formato SBC, conforme o roteiro. O
código-fonte fica em `article/` e o repositório é a fonte de verdade.

Para começar: crie um projeto a partir do
[template SBC](https://www.overleaf.com/latex/templates/sbc-conferences-template-updated-sbc-template-dot-sty-v2017/pyhttxftxjqn),
que já traz `sbc-template.sty` e `sbc.bst`, e substitua o conteúdo pelos
arquivos de `article/`. Detalhes em `article/README.md`.

Para validar localmente sem instalar o TeX Live completo, pode-se usar o
Tectonic: `cd article && tectonic main.tex`. A conferência oficial de aparência
continua sendo feita no Overleaf com pdfLaTeX. A coleta definitiva foi feita
em uma VM VirtualBox recriável, descrita em `config/vm.yaml`.

## Reprodutibilidade

Três garantias sustentam a reprodução dos resultados:

1. **O desenho é um arquivo.** `config/experimento.yaml` define fatores,
   níveis, repetições, workload e procedimento. O hash desse arquivo entra no
   identificador da execução, então nenhum conjunto de dados fica órfão da
   versão do desenho que o produziu.

2. **O ambiente é medido, não presumido.** Cada rodada grava um manifesto
   antes e outro depois, com kernel, topologia de CPU, governor, turbo, THP,
   swap, temperatura e versões de software. As seções de hardware e software do
   artigo saem desses arquivos.

3. **A ordem é sorteada com semente fixa.** As execuções são embaralhadas para
   que a deriva térmica não se confunda com o efeito do tratamento, e a
   semente em `config/experimento.yaml` reproduz exatamente a mesma ordem.

Leia `docs/ambiente.md` antes de interpretar qualquer resultado: ele lista os
confundidores conhecidos desta máquina e o que foi feito a respeito de cada um.

## Licença

O código (scripts, workload e análise) está sob a licença MIT, em
[`LICENSE`](LICENSE). Os dados em `data/` e o texto do artigo estão sob a
licença CC BY 4.0, em [`data/LICENSE.md`](data/LICENSE.md), que também traz a
forma de citar o trabalho. Os arquivos do modelo da SBC em `article/` mantêm a
licença original.
