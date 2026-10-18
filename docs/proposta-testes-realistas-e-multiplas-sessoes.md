# Proposta de extensão: múltiplas sessões e validação com jogo real

**Destinatário:** Alan

**Projeto:** Contenção de CPU em servidores de Cloud Gaming

**Objetivo:** registrar uma possível evolução do experimento atual, sem alterar
nem atrasar a coleta principal já planejada.

## Resumo da proposta

O experimento atual usa um servidor sintético de Cloud Gaming e processos do
`stress-ng` como carga concorrente. Essa escolha é adequada para identificar a
causa da degradação: o custo de CPU por quadro é controlado e conseguimos medir
diretamente espera na fila de execução, preempções, latência de quadro e prazos
perdidos.

Depois de concluir esse experimento controlado, podemos aumentar a validade
prática dos resultados em duas etapas:

1. substituir os processos genéricos do `stress-ng` por várias sessões
   sintéticas de Cloud Gaming executadas simultaneamente;
2. testar a política de mitigação mais promissora com codificação de vídeo e,
   posteriormente, com um jogo e uma pilha de streaming reais.

Essas etapas são extensões. Elas não substituem a coleta principal e não devem
ser iniciadas antes de validarmos o piloto atual.

## Por que não começar diretamente com um jogo real

Um jogo real aumenta bastante a quantidade de variáveis que não conseguimos
controlar. O custo de renderização muda conforme a cena, a movimentação, a
resolução e as configurações gráficas. Além disso, dentro de uma máquina virtual
sem aceleração gráfica, a renderização pode cair para software e transformar o
teste em outra carga de CPU, sem representar corretamente um servidor de jogos.

Por isso, a ordem mais segura é começar com uma carga determinística, confirmar
o mecanismo de Sistema Operacional que causa a degradação e somente depois
verificar se o resultado continua válido em uma aplicação realista.

## Etapa 1 — múltiplas sessões sintéticas

### Pergunta experimental

> Quantas sessões simultâneas o hospedeiro suporta antes de degradar a cauda da
> latência e em que medida isolamento, cotas ou pesos de CPU preservam a
> qualidade e a justiça entre as sessões?

### Desenho inicial

Uma instância do `cgserver` seria definida como **sessão-alvo**. As demais
instâncias representariam outros jogadores concorrendo pelos mesmos recursos.

- sessões concorrentes: 0, 1, 2 e 4;
- taxa de cada sessão: 60 fps;
- mesmo custo de renderização e codificação em todas as sessões;
- uma porta UDP, um diretório de saída e um cgroup para cada sessão;
- três repetições por configuração no piloto;
- dez repetições somente se o piloto mostrar efeito e custo viáveis;
- ordem de execução aleatorizada, com semente registrada.

### Configurações mínimas do piloto

1. todas as sessões compartilhando CPUs sem mitigação;
2. sessão-alvo com `cpu.weight` maior;
3. sessões concorrentes limitadas por `cpu.max`;
4. sessão-alvo isolada em CPUs próprias.

Outras configurações só seriam adicionadas se responderem a uma pergunta
experimental diferente.

### Métricas necessárias

As métricas precisam ser registradas para cada sessão, e não apenas para a
sessão favorecida:

- média, p95 e p99 da latência de quadro;
- FPS efetivo e percentual de prazos perdidos;
- espera na fila de execução e preempções;
- utilização e pressão de CPU do hospedeiro;
- tempo de estrangulamento causado por `cpu.max`;
- dispersão do desempenho entre sessões;
- maior quantidade de sessões que ainda atende ao limite de qualidade.

É importante medir justiça: melhorar a sessão-alvo sacrificando silenciosamente
as demais não representa aumento de capacidade do servidor.

### O que já pode ser reaproveitado

O `cgserver` já aceita rótulo, arquivo de saída, destino UDP e iterações fixas.
O `cgclient` já aceita porta e arquivo de saída. A instrumentação e os mecanismos
de afinidade, isolamento, `cpu.max`, `cpu.weight` e prioridade também já existem.

O principal trabalho adicional seria adaptar o orquestrador para:

- iniciar e encerrar vários pares `cgserver`/`cgclient`;
- criar e validar um cgroup por sessão;
- impedir conflitos de portas e arquivos;
- agregar os CSVs mantendo a identificação de cada sessão;
- calcular capacidade total e justiça entre sessões.

Quando a demanda ultrapassar a capacidade física, nenhuma configuração do
escalonador criará capacidade adicional. Nesse ponto, um sistema real precisaria
de controle de admissão, migração de sessões ou redução de FPS e qualidade.

## Etapa 2 — codificação de vídeo real

Antes de introduzir um jogo completo, podemos validar o resultado com FFmpeg e
codificação H.264. Já existe o script `scripts/workload/executar_ffmpeg.sh`, que
escolhe `libx264` ou `libopenh264` e registra o progresso por quadro.

Essa etapa verificaria se a mitigação que funcionou no servidor sintético
continua eficaz quando o trabalho inclui um codificador de vídeo real. O script
ainda precisa ser validado no ambiente de coleta e integrado ao driver do
experimento.

Piloto sugerido:

1. FFmpeg sozinho, como baseline;
2. FFmpeg com contenção e sem mitigação;
3. FFmpeg com contenção e a melhor mitigação encontrada no experimento
   principal.

Não é necessário repetir imediatamente todas as 19 configurações. O objetivo
dessa etapa é validar externamente o resultado principal, não refazer todo o
experimento.

## Etapa 3 — jogo e streaming reais

A última etapa usaria uma pilha como Sunshine no servidor e Moonlight no
cliente, executando um jogo ou benchmark com trajetória reproduzível.

Antes desse teste, precisaríamos decidir:

- qual jogo ou benchmark permite repetir a mesma cena;
- se a execução será no hospedeiro ou em VM com acesso adequado à GPU;
- resolução, FPS, bitrate e codificador;
- codificação por CPU ou por hardware;
- como automatizar a cena e sincronizar o início das medições;
- como coletar latência no servidor e no cliente;
- qual política, entre as avaliadas anteriormente, será comparada.

O desenho mínimo deve continuar usando o encadeamento:

1. jogo e streaming sem concorrência;
2. jogo e streaming com carga concorrente;
3. jogo e streaming com carga e a mitigação selecionada.

Para reduzir variação, o ideal é usar benchmark interno, replay ou sequência de
movimentos automatizada. Uma partida manual não oferece repetibilidade suficiente
para comparação estatística.

## Ordem recomendada

1. concluir e validar o piloto atual com `stress-ng`;
2. executar a coleta principal controlada;
3. identificar a mitigação mais promissora;
4. realizar um piloto com uma sessão-alvo e uma ou duas sessões sintéticas
   concorrentes;
5. ampliar o teste de múltiplas sessões se o resultado for informativo;
6. validar a melhor política com FFmpeg;
7. se houver tempo e infraestrutura, executar o teste final com Sunshine,
   Moonlight e um jogo ou benchmark reproduzível.

## Decisões para o grupo

Para avançarmos depois da coleta principal, precisamos confirmar:

1. se a extensão fará parte do artigo ou ficará registrada apenas como trabalho
   futuro;
2. se o notebook destinado à coleta permite executar várias sessões sem
   interferência externa;
3. se há GPU e configuração adequadas para Sunshine/Moonlight;
4. qual jogo ou benchmark será usado;
5. quanto tempo de coleta adicional o cronograma comporta.

## Recomendação

A recomendação é manter o experimento controlado como núcleo do trabalho. O
teste de múltiplas sessões é a primeira extensão porque reaproveita quase toda a
infraestrutura já pronta e aproxima o cenário de um servidor com vários
jogadores. A validação com FFmpeg vem em seguida, por adicionar codificação real
sem perder completamente o controle. O teste com jogo real deve ser o último
passo, limitado à melhor política encontrada e a poucas configurações bem
definidas.

Assim, preservamos a explicação causal exigida pela disciplina e acrescentamos
evidência de que o resultado também é relevante em um cenário mais próximo do
uso real.
