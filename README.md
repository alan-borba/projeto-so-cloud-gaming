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

- [Estrutura do repositório](#estrutura-do-repositório)
- [Requisitos](#requisitos)
- [Preparação do ambiente](#preparação-do-ambiente)
- [Executando os experimentos](#executando-os-experimentos)
- [Análise e gráficos](#análise-e-gráficos)
- [O artigo](#o-artigo)
- [Reprodutibilidade](#reprodutibilidade)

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
│   ├── raw/        saída bruta de cada execução (não versionada)
│   └── processed/  tabelas tidy derivadas, pequenas e versionadas
├── analysis/       estatística, gráficos e tabelas em LaTeX
├── article/        artigo no formato SBC
├── entregaveis/    os cinco entregáveis da disciplina
└── docs/           ambiente, metodologia e decisões de projeto
```

## Requisitos

Linux com **cgroup v2**, **systemd** e kernel com **PSI** habilitado. O
projeto foi desenvolvido em Fedora 43, kernel 7.1.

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

As tabelas são copiadas para `article/tabelas/` e as figuras para
`article/figuras/`, de modo que o artigo nunca contenha número digitado à mão.

## O artigo

O artigo é escrito no **Overleaf**, no formato SBC, conforme o roteiro. O
código-fonte fica em `article/` e o repositório é a fonte de verdade.

Para começar: crie um projeto a partir do
[template SBC](https://www.overleaf.com/latex/templates/sbc-conferences-template-updated-sbc-template-dot-sty-v2017/pyhttxftxjqn),
que já traz `sbc-template.sty` e `sbc.bst`, e substitua o conteúdo pelos
arquivos de `article/`. Detalhes em `article/README.md`.

Para validar localmente sem instalar o TeX Live completo, pode-se usar o
Tectonic: `cd article && tectonic main.tex`. A conferência oficial de aparência
continua sendo feita no Overleaf com pdfLaTeX. A coleta definitiva será feita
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
