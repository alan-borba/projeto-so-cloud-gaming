# O que Alan precisa fazer para concluirmos o 3º Entregável

**Prazo informado:** 19/10/2026 às 13:00

**Objetivo:** executar no ambiente adequado os testes que ainda faltam e
devolver as evidências necessárias para finalizar o documento.

## Resposta direta

Sim: a maior parte da infraestrutura já existe. Temos a VM, os scripts, a
automação, a instrumentação, dados e gráficos da validação da VM, o guia de
execução e uma versão inicial do documento no Overleaf.

O principal trabalho experimental que falta é executar na VM:

1. a validação final do ambiente;
2. os testes de aceite dos mecanismos;
3. o piloto completo de 57 execuções;
4. a geração ou devolução dos dados para análise.

Depois disso, ainda será necessário analisar os resultados e preencher as
partes pendentes do Overleaf. Essa etapa pode ser concluída por Carlos assim que
Alan devolver os dados.

Portanto, não falta construir o experimento do zero. Falta comprovar, com uma
execução nova e válida, que o experimento integrado funciona como planejado.

## O que já está pronto

- VM Fedora 43 criada e exportada;
- VM validada no notebook do Alan;
- 10 de 10 mecanismos críticos aprovados;
- servidor e cliente sintéticos de Cloud Gaming;
- carga concorrente;
- driver automatizado;
- calibração única por rodada;
- coleta de métricas de quadro, entrega, sistema, processo e cgroup;
- mecanismos de afinidade, isolamento, `cpu.max`, `cpu.weight` e prioridade;
- scripts de validação da VM;
- dados reais da validação do hospedeiro;
- dois gráficos da validação;
- relatório de problemas metodológicos;
- pipeline de análise;
- Parte I do E3 iniciada;
- projeto `overleaf-e3` preparado;
- guia detalhado de execução;
- Plano B caso o piloto não termine.

## Por que o piloto precisa rodar com Alan

O desenho usa uma VM com 6 vCPUs:

- vCPUs 0–3 para o experimento;
- vCPUs 0–1 para o servidor;
- vCPUs 2–3 para a carga isolada;
- vCPUs 4–5 para cliente, driver e coletores.

A máquina do Carlos possui somente 2 núcleos físicos e 4 processadores lógicos.
Executar nela exigiria sobrealocar CPUs ou misturar instrumentação e workload,
alterando o desenho experimental.

O notebook do Alan já foi usado para validar a VM e possui a capacidade
necessária. Por isso, ele deve ser o hospedeiro do piloto.

## Dependência antes de Alan começar

Carlos deve primeiro enviar um repositório integrado ou bundle contendo:

- arquivos novos do pacote do Alan;
- código completo da Fase 1;
- `config/piloto.yaml` atualizado;
- documentos de apoio;
- commit identificado.

Alan não deve usar a pasta parcial `projeto-so` do pacote como um repositório
independente. Ela contém apenas arquivos novos.

Ao receber o bundle, Alan deve conferir:

```bash
cd ~/projeto-so
git status
git log --oneline -3
```

O último commit deve ser o commit de integração enviado por Carlos e não deve
haver alterações desconhecidas antes dos testes.

## Etapa 1 — reservar o ambiente

Alan precisa reservar aproximadamente uma hora para a coleta, além do tempo dos
testes de aceite.

Antes de iniciar:

- notebook ligado à tomada;
- hospedeiro sem uso interativo;
- navegador, jogos e sincronizadores fechados;
- atualizações automáticas e tarefas pesadas paradas;
- VM acessível por SSH;
- espaço em disco conferido;
- afinidade da VM mantida conforme a validação anterior.

O computador não deve ser usado durante o piloto. O VirtualBox não informa ao
convidado toda a interferência causada pelo hospedeiro.

## Etapa 2 — preparar e validar a VM

Dentro da VM:

```bash
cd ~/projeto-so
make setup
scripts/vm/validar_convidado.sh --rotulo vm-alan-e3
make capacidades
make verificar
make plano CONFIG=config/piloto.yaml
make simular CONFIG=config/piloto.yaml
```

Resultados esperados:

| Verificação | Resultado esperado |
|---|---|
| compilação | `cgserver` e `cgclient` compilados |
| validação da VM | 10 de 10 itens críticos |
| capacidades | mecanismos necessários disponíveis |
| verificador | nenhum bloqueio real |
| plano do piloto | 19 configurações e 57 execuções |
| simulação | comandos coerentes e cgroups agrupados corretamente |

Se o plano mostrar apenas 4 configurações e 12 execuções, Alan não deve iniciar
o piloto. Isso significa que o arquivo antigo ainda está ativo.

O resultado não crítico `cpu_max_entrega nao` pode acontecer mesmo com a cota
corretamente aplicada. Nesse caso, verificar `cpu.max` e `cpu.stat` e registrar
quanto da cota foi realmente entregue.

## Etapa 3 — executar os testes de aceite

Antes das 57 execuções, Alan deve testar separadamente:

- `cpu_max`;
- `cpu_weight`;
- prioridade;
- isolamento;
- contenção 8 sem mitigação.

Comandos:

```bash
cd ~/projeto-so

for p in cpu_max cpu_weight prioridade isolamento; do
  scripts/executar_experimento.sh \
    --config config/piloto.yaml \
    --rotulo "aceite-$p" \
    --apenas "contencao=4,mitigacao=$p" || echo "FALHOU: $p"
done

scripts/executar_experimento.sh \
  --config config/piloto.yaml \
  --rotulo aceite-descarte \
  --apenas contencao=8,mitigacao=nenhuma || echo "FALHOU: descarte"
```

Alan deve confirmar:

- [ ] existe uma única calibração por rodada;
- [ ] todas as execuções usam o mesmo par de iterações;
- [ ] o trabalho de CPU por quadro permanece aproximadamente constante;
- [ ] todos os workers ficam no mesmo cgroup no perfil `cpu_max`;
- [ ] a cota `cpu.max` está aplicada;
- [ ] `nr_throttled` cresce durante o teste;
- [ ] o nível 8 produz descarte sem atraso acumulado;
- [ ] cada mitigação é conferida no `execucao.json`;
- [ ] driver, cliente e coletores ficam nas vCPUs 4–5;
- [ ] servidor e carga permanecem nas vCPUs 0–3;
- [ ] prioridade usa `SCHED_FIFO` com prioridade 20;
- [ ] `cpu.weight` usa 10000 no servidor e 1 na carga;
- [ ] a carga começa antes do servidor no perfil `cpu_weight`.

Se algum item crítico falhar, Alan deve preservar os dados, registrar o erro e
avisar o grupo antes de iniciar o piloto completo.

## Etapa 4 — rodar o piloto completo

O piloto deve conter:

- 19 configurações;
- 3 repetições;
- 57 execuções;
- 20 segundos medidos;
- 5 segundos de aquecimento;
- 5 segundos de resfriamento;
- 2 tentativas em caso de falha.

Executar dentro de `tmux`:

```bash
tmux new -s piloto
cd ~/projeto-so
make piloto 2>&1 | tee /tmp/piloto.log
```

Para sair sem interromper: `Ctrl+B`, depois `D`.

Para retornar: `tmux attach -t piloto`.

Durante a execução, Alan não deve usar o notebook.

Ao final, registrar:

- identificador da rodada;
- horário inicial e final;
- duração total;
- quantidade executada;
- quantidade `ok`;
- quantidade com falha;
- tamanho do diretório da rodada;
- caminho do log.

O resultado ideal é 57 execuções `ok`. Se houver falhas, elas devem permanecer
nos dados e ser explicadas.

## Etapa 5 — gerar a análise inicial

Alan pode executar:

```bash
cd ~/projeto-so
make analisar
cat "data/raw/$(cat data/raw/.ultima-rodada)/relatorio.md"
ls analysis/figuras analysis/tabelas
```

Se houver tempo, deve conferir:

- estabilidade do baseline;
- efeito da contenção;
- descarte no nível 8;
- espera na fila em relação à latência;
- funcionamento de todas as mitigações;
- CPU por quadro como sinal de interferência do hospedeiro;
- uso real da cota no perfil `cpu_max`.

Não é responsabilidade de Alan concluir as hipóteses com esses dados. O piloto
tem poucas repetições e serve para validar o método.

## Etapa 6 — devolver os artefatos

Alan deve devolver ao Carlos:

- commit usado no piloto;
- `config/piloto.yaml` executado;
- resultado da validação da VM;
- rodadas dos testes de aceite;
- rodada completa do piloto;
- `calibracao.json`;
- manifestos inicial e final;
- `plano.tsv`;
- `resumo.csv`;
- `execucao.log`;
- todos os CSVs de métricas;
- `execucao.json` de cada execução;
- relatório gerado;
- figuras e tabelas;
- lista de falhas ou problemas observados.

Como parte dos dados é ignorada pelo Git, conferir a inclusão antes de gerar o
bundle:

```bash
cd ~/projeto-so
RUN=$(cat data/raw/.ultima-rodada)

git add -f "data/raw/$RUN" data/raw/*aceite* \
  analysis/figuras analysis/tabelas
git add -A data/validacao-vm config article analysis scripts docs

git status
git diff --cached --stat
```

Depois de conferir o que será incluído:

```bash
git -c user.name="Alan Borba" \
    -c user.email="alan.borba@academico.ifpb.edu.br" \
    commit -m "Executa piloto do 3o Entregavel na VM"

git bundle create ~/entregavel3-retorno.bundle --all
```

O bundle e, se necessário, um ZIP separado devem ser enviados ao Carlos.

## O que Carlos fará depois

Após receber os dados, Carlos ficará responsável por:

1. importar o bundle;
2. conferir integridade e completude dos arquivos;
3. analisar os 16 critérios metodológicos;
4. revisar gráficos e tabelas;
5. preencher as marcações pendentes da Parte I;
6. gerar macros para os números citados;
7. compilar e revisar o Overleaf;
8. preparar o PDF final.

## Confirmações que Alan precisa fornecer

Antes de começarmos, Alan deve responder:

- [ ] Posso executar o piloto no meu notebook?
- [ ] Consigo reservar cerca de uma hora com a máquina ociosa e na tomada?
- [ ] A VM `projeto-so-fedora43` continua funcionando?
- [ ] Tenho espaço suficiente para os dados?
- [ ] Confirmamos o piloto completo com 19 configurações e 57 execuções?
- [ ] O rótulo `2o Entregavel - 05/10/2026` existe no Overleaf?
- [ ] Qual é o canal final de submissão?

## Jogos reais e múltiplas sessões

Alan não precisa executar jogos reais, FFmpeg, Sunshine, Moonlight ou várias
sessões neste entregável.

Esses testes estão documentados como próximas etapas. Implementá-los agora
aumentaria o escopo e colocaria em risco o piloto obrigatório. Eles podem ser
mencionados na conclusão como extensão futura, seguindo esta ordem:

1. múltiplas sessões sintéticas;
2. validação com FFmpeg;
3. jogo e streaming reais.

## Plano B

Se o piloto completo falhar ou não terminar a tempo, Alan deve devolver:

- validação da VM;
- testes de aceite realizados;
- dados e logs das tentativas;
- descrição de cada falha;
- impacto metodológico;
- correção proposta.

Não apagar falhas, inventar resultados ou reutilizar os números inválidos do
piloto de 08/09. O enunciado aceita a identificação de problemas metodológicos
como parte central deste marco.

## Critério de conclusão da tarefa do Alan

A parte de Alan estará concluída quando Carlos receber:

1. validação final da VM;
2. evidência dos testes de aceite;
3. rodada do piloto ou documentação completa da falha;
4. dados brutos e logs;
5. figuras, tabelas e relatório disponíveis;
6. bundle ou ZIP íntegro com identificação do commit executado.
