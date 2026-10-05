# Extensão futura: múltiplas sessões sintéticas de Cloud Gaming

## Estado da proposta

Esta é uma possibilidade de experimento posterior. Ela não substitui nem altera o
desenho experimental atual com `stress-ng` e não faz parte da coleta definitiva já
planejada.

## Motivação

O experimento principal usa trabalhadores do `stress-ng` como vizinhos
CPU-bound controlados. Isso permite estudar o efeito puro da contenção e comparar
os mecanismos do Linux com pouca variação entre execuções.

Uma extensão com várias instâncias do `cgserver` aproximaria a carga de um
hospedeiro de Cloud Gaming com vários jogadores. Cada instância representaria uma
sessão que precisa produzir 60 quadros por segundo dentro do próprio prazo.

## Pergunta experimental possível

> Quantas sessões sintéticas simultâneas o hospedeiro suporta antes de degradar a
> cauda da latência e em que medida isolamento, cotas ou pesos de CPU preservam a
> qualidade e a justiça entre as sessões?

## Desenho inicial sugerido

Uma instância seria definida como **sessão-alvo** e teria todas as métricas
acompanhadas. Outras instâncias do mesmo servidor seriam adicionadas como sessões
concorrentes.

- Quantidade de sessões concorrentes: 0, 1, 2 e 4 inicialmente.
- Taxa por sessão: 60 fps.
- Trabalho por quadro: as mesmas iterações de renderização e codificação obtidas
  em uma única calibração anterior à rodada.
- Duração e aquecimento: iguais aos do experimento principal.
- Repetições: começar com três no piloto e usar dez na coleta definitiva, caso o
  custo da rodada permaneça viável.
- Ordem: aleatorizada com semente registrada.

O piloto deve começar com poucas combinações:

1. todas as sessões compartilhando a partição sem mitigação;
2. sessão-alvo com `cpu.weight` maior;
3. sessões concorrentes limitadas por `cpu.max`;
4. sessão-alvo isolada em CPUs próprias.

Depois do piloto, outros perfis podem ser incluídos apenas se responderem a uma
pergunta distinta.

## Aplicação da contenção

Cada sessão deve executar em um processo e em um `cgroup` identificável. Assim,
os mesmos mecanismos estudados no experimento principal podem ser aplicados a
sessões reais do modelo:

- **afinidade:** limita as CPUs nas quais cada sessão pode executar;
- **isolamento:** reserva CPUs para a sessão-alvo e mantém concorrentes fora delas;
- **`cpu.max`:** estabelece uma cota máxima para cada sessão ou conjunto de
  sessões concorrentes;
- **`cpu.weight`:** define preferências relativas quando as sessões disputam CPU;
- **prioridade:** altera a ordem de atendimento, com cuidado para não causar
  inanição nas demais sessões.

Além dessas políticas, um sistema real precisaria de **controle de admissão**.
Quando a demanda total ultrapassa a capacidade física, o escalonador apenas
redistribui a degradação; ele não cria capacidade. Nesse caso, seria necessário
rejeitar ou mover novas sessões, ou reduzir FPS e qualidade.

## Métricas

Não basta medir apenas a sessão favorecida. Devem ser registrados por sessão e
para o hospedeiro:

- média, p95 e p99 da latência de quadro;
- FPS efetivo e taxa de prazos perdidos;
- espera na fila de execução e preempções;
- utilização e pressão de CPU;
- estrangulamento causado por cota;
- dispersão do desempenho entre sessões, para avaliar justiça;
- quantidade máxima de sessões que ainda atende ao limite de qualidade definido.

Melhorar a sessão-alvo sacrificando silenciosamente todas as outras não deve ser
interpretado como aumento de capacidade.

## Aproveitamento da implementação existente

O `cgserver` já aceita rótulo, arquivo de saída, destino UDP e iterações fixas de
renderização e codificação. O `cgclient` já aceita porta e arquivo de saída. Isso
permite executar várias instâncias com:

- rótulos e diretórios separados;
- uma porta UDP diferente para cada cliente;
- as mesmas iterações calibradas em todas as sessões;
- um `cgroup` por sessão.

O principal trabalho adicional seria adaptar o orquestrador para iniciar e parar
vários pares `cgserver`/`cgclient`, criar os `cgroups`, validar as políticas e
agregar os CSVs sem misturar as sessões.

## Ordem recomendada de evolução

1. concluir o experimento controlado com `stress-ng`;
2. executar um piloto pequeno com uma sessão-alvo e uma ou duas concorrentes;
3. ampliar a quantidade de sessões e avaliar capacidade e justiça;
4. testar a política mais promissora com um jogo e uma pilha de streaming reais.

Essa ordem separa a explicação causal do mecanismo, a validação com múltiplas
sessões e, por fim, a validade prática em um jogo real.
