# Compilacao dos programas de carga do experimento.
#
# -O2 com -fno-fast-math: precisamos de otimizacao para que o custo por quadro
# seja realista, mas nada que reordene o relogio ou elimine os laços de
# trabalho. O sumidouro volatile no codigo garante que os kernels sobrevivam.

CC      ?= gcc
CFLAGS  ?= -O2 -Wall -Wextra -std=c11
LDFLAGS ?=
BIN      = bin
ALVOS    = $(BIN)/cgserver $(BIN)/cgclient

.PHONY: all limpar
all: $(ALVOS)

$(BIN):
	@mkdir -p $(BIN)

$(BIN)/cgserver: cgserver.c | $(BIN)
	$(CC) $(CFLAGS) -o $@ $< $(LDFLAGS)

$(BIN)/cgclient: cgclient.c | $(BIN)
	$(CC) $(CFLAGS) -o $@ $< $(LDFLAGS)

limpar:
	rm -rf $(BIN)
