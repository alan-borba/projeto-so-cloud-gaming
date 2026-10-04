# Opções de questão de pesquisa e hipótese

> **Decisão final:** adotou-se o recorte A, condensado no texto aprovado em
> uma questão de pesquisa e uma hipótese, cada uma com duas partes. Este arquivo
> permanece apenas como registro histórico da discussão.

Para decidir na call em vez de redigir do zero. As três opções usam o mesmo
ambiente experimental já implementado; mudam o recorte e, portanto, o que o
artigo promete responder.

---

## Opção A — Efeito da contenção e eficácia das mitigações (recomendada)

É a que está no rascunho do entregável.

**RQ1** Qual é o impacto da contenção de CPU sobre os percentis p95 e p99 do
tempo de quadro de um servidor de Cloud Gaming?
**RQ2** Em que medida afinidade, particionamento, `cpu.max`, `cpu.weight` e
prioridade recuperam o desempenho perdido, e a que custo?
**RQ3** Qual mecanismo do Sistema Operacional explica a degradação?

**H1** A contenção degrada a cauda desproporcionalmente em relação à média.
**H2** O particionamento reduz o p99 mais do que a reponderação por peso.
**H3** A espera na fila de execução explica a variação nos percentis altos.

**A favor:** cobre baseline, perturbação e mitigação por completo, que é o
encadeamento que o roteiro exige; já validada por piloto; rende comparação entre
cinco mecanismos, material suficiente para 15 páginas.
**Contra:** é o desenho mais longo. Cerca de 5 h de coleta definitiva.

---

## Opção B — Ponto de ruptura da consolidação

Recorte mais estreito e mais aplicado.

**RQ1** Quantas aplicações concorrentes um hospedeiro suporta antes que a taxa
de prazos perdidos de uma sessão de Cloud Gaming ultrapasse um limiar aceitável?
**RQ2** Como cada mecanismo de isolamento desloca esse ponto de ruptura?

**H1** Existe um ponto de ruptura abrupto, e não uma degradação linear, porque a
perda de prazo só aparece quando o tempo de espera acumulado no período supera a
folga do orçamento de quadro.
**H2** O particionamento desloca o ponto de ruptura para além do número de
núcleos reservados, ao passo que a reponderação por peso apenas o adia.

**A favor:** pergunta com resposta direta e utilidade operacional evidente; o
gráfico principal é uma curva única e muito legível.
**Contra:** exige mais níveis do fator de contenção, e o limiar de aceitação
precisa ser justificado com referência externa.

---

## Opção C — Custo do isolamento

Inverte a pergunta: em vez de "quanto o isolamento ajuda", pergunta "quanto ele
custa".

**RQ1** Qual é o custo, em capacidade ociosa e em vazão agregada do hospedeiro,
de cada mecanismo de isolamento que protege a sessão de Cloud Gaming?
**RQ2** Existe um mecanismo que preserve a latência de cauda sem reservar
capacidade exclusiva?

**H1** O particionamento preserva a latência ao preço de capacidade ociosa
proporcional aos núcleos reservados.
**H2** O `cpu.weight` preserva a vazão agregada mas não a latência de cauda,
porque repondera sem impedir preempção.

**A favor:** é a pergunta que o roteiro sugere ao pedir "em quais condições essa
solução é realmente vantajosa"; poucos trabalhos medem o lado do custo.
**Contra:** exige medir também a vazão das aplicações concorrentes, o que
acrescenta uma variável dependente e mais instrumentação.

---

## Recomendação

Começar pela **Opção A**, que já está implementada e validada. As Opções B e C
podem entrar como subseções da Discussão sem exigir nova coleta: o mesmo conjunto
de dados responde a parte delas.
