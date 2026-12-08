# ============================================================================
# Makefile - ponto de entrada unico do projeto.
#
#   make setup       prepara o ambiente (compila o workload, sincroniza Python)
#   make verificar   diz se a maquina esta apta a coletar dados
#   make piloto      rodada curta, para validar a cadeia inteira
#   make experimento rodada definitiva do desenho em config/experimento.yaml
#   make analisar    figuras, tabelas e relatorio da rodada mais recente
#   make resultados  todos os numeros, tabelas e figuras de resultados do artigo
#   make tudo        setup, verificar, piloto e analisar em sequencia
#
# Alvos auxiliares: deps, fixar-host, restaurar-host, capacidades, plano,
#                   simular, limpar, limpar-dados, formatar.
# ============================================================================

SHELL      := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := ajuda

# Caminhos relativos de proposito: o diretorio do workspace contem espacos, e
# make trataria um alvo com espaco como varios alvos.
VENV       := .venv
PY         := uv run python
CONFIG     ?= config/experimento.yaml
RUN        ?=

# Rodadas usadas no artigo (4o e 5o Entregaveis), todas versionadas.
DEFINITIVA   := data/raw/20261110-212011__definitiva__g5661a1b__c2b626895
ACEITE_E4    := data/raw/20261110-210856__aceite-e4__ge28b397__cca3190a3
VALIDACAO_E4 := data/validacao-vm/20261110-210730__vm-e4
ESCALONADOR  := data/validacao-vm/20261111-escalonador-pos-coleta/escalonador.txt
COMPLEMENTAR := data/raw/20261208-011949__complementar-cota__gcb9d72b__c71d64132
FATIA_BANDA  := data/validacao-vm/20261208-fatia-banda/fatia.txt

.PHONY: ajuda setup deps verificar verificar-estrito piloto experimento simular plano \
        planejamento analisar resultados overleaf entregavel2 fixar-host restaurar-host capacidades limpar \
        limpar-dados lint tudo

ajuda:
	@echo "Projeto Final de Sistemas Operacionais - contencao em Cloud Gaming"
	@echo
	@echo "  make setup           compila o workload e sincroniza o ambiente Python"
	@echo "  make deps            instala as dependencias de sistema (pede sudo)"
	@echo "  make verificar       porteiro de ambiente; recusa coleta em condicoes ruins"
	@echo "  make piloto          rodada curta de validacao (config/piloto.yaml)"
	@echo "  make experimento     rodada definitiva (CONFIG=$(CONFIG))"
	@echo "  make analisar        figuras, tabelas e relatorio (RUN=<run_id> opcional)"
	@echo "  make resultados      regenera os resultados do artigo a partir dos dados"
	@echo "  make planejamento    tabelas e figura do desenho, sem executar coleta"
	@echo "  make overleaf        gera article-overleaf.zip para envio"
	@echo "  make entregavel2     gera as fontes do documento separado"
	@echo
	@echo "  make fixar-host      governor, turbo e contadores para medicao (sudo)"
	@echo "  make restaurar-host  devolve a maquina ao estado original (sudo)"
	@echo "  make capacidades     mostra quais mitigacoes funcionam nesta maquina"
	@echo "  make plano           imprime o plano de execucao sem rodar nada"
	@echo "  make simular         monta os comandos de cada execucao, sem medir"
	@echo "  make limpar          remove binarios e figuras geradas"
	@echo "  make limpar-dados    remove data/raw (irreversivel, pede confirmacao)"

# ---------------------------------------------------------------------------
setup: $(VENV)/.sincronizado
	@$(MAKE) --no-print-directory -C scripts/workload
	@echo "ambiente pronto. Proximo passo: make verificar"

$(VENV)/.sincronizado: pyproject.toml
	@command -v uv >/dev/null || { echo "uv nao encontrado: https://docs.astral.sh/uv/"; exit 1; }
	uv sync
	@touch $@

deps:
	@scripts/setup/instalar_dependencias.sh

verificar:
	@scripts/setup/verificar_ambiente.sh --config $(CONFIG)

verificar-estrito:
	@scripts/setup/verificar_ambiente.sh --config $(CONFIG) --estrito

capacidades:
	@bash -c 'source scripts/lib/isolamento.sh && relatar_capacidades'

# ---------------------------------------------------------------------------
plano: $(VENV)/.sincronizado
	@$(PY) scripts/lib/expandir_plano.py $(CONFIG) --resumo

planejamento: $(VENV)/.sincronizado
	@$(PY) analysis/gerar_planejamento.py

simular:
	@scripts/executar_experimento.sh --config $(CONFIG) --simular

piloto:
	@scripts/executar_experimento.sh --config config/piloto.yaml --rotulo piloto

experimento:
	@scripts/executar_experimento.sh --config $(CONFIG)

# ---------------------------------------------------------------------------
analisar:
	@$(PY) analysis/gerar_relatorio.py $(RUN)

# Resultados do artigo: coleta definitiva (4o Entregavel) e teste complementar
# da cota (5o). Saem identicos, byte a byte, aos versionados em article/.
resultados: $(VENV)/.sincronizado
	@$(PY) analysis/gerar_resultados.py $(DEFINITIVA) --aceite $(ACEITE_E4) \
		--validacao $(VALIDACAO_E4) --escalonador $(ESCALONADOR)
	@$(PY) analysis/gerar_complementar.py $(COMPLEMENTAR) --referencia $(DEFINITIVA) \
		--fatia $(FATIA_BANDA)

overleaf:
	@$(PY) scripts/empacotar_overleaf.py

entregavel2: planejamento
	@$(PY) analysis/gerar_entregavel2.py

fixar-host:
	@sudo -E scripts/env/fixar_host.sh

restaurar-host:
	@sudo -E scripts/env/restaurar_host.sh

# ---------------------------------------------------------------------------
tudo: setup verificar piloto analisar

limpar:
	@$(MAKE) --no-print-directory -C scripts/workload limpar
	@rm -f analysis/figuras/*.pdf analysis/figuras/*.png analysis/tabelas/*.tex
	@rm -f article/figuras/*.pdf article/tabelas/*.tex
	@echo "binarios e artefatos gerados removidos"

limpar-dados:
	@read -r -p "Apagar TODO o conteudo de data/raw? [s/N] " r; \
	 if [[ "$$r" == "s" || "$$r" == "S" ]]; then \
	   rm -rf data/raw/*; touch data/raw/.gitkeep; echo "data/raw esvaziado"; \
	 else echo "cancelado"; fi

# Só correções seguras. `ruff format` não entra aqui de propósito: ele
# reescreveria quebras de linha escolhidas para deixar o código legível ao lado
# do texto do artigo, e o diff resultante esconderia mudanças reais.
lint:
	@uv run --extra dev ruff check --fix analysis scripts
