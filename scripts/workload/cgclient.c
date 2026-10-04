/* ==========================================================================
 * cgclient.c - receptor dos quadros do cgserver, mede latencia e perdas.
 *
 * Representa o lado do jogador em uma sessao de Cloud Gaming. Recebe um
 * pacote UDP por quadro e registra, para cada um, a latencia de entrega e o
 * jitter em relacao ao quadro anterior. A sequencia numerada permite contar
 * perdas e reordenacoes.
 *
 * A latencia so faz sentido quando servidor e cliente compartilham o mesmo
 * CLOCK_MONOTONIC, ou seja, quando rodam na mesma maquina ou na mesma VM.
 * Em maquinas distintas os relogios nao sao comparaveis e apenas o jitter e o
 * numero de perdas continuam validos; o cabecalho do CSV registra o modo.
 *
 * Exemplo: cgclient --porta 9000 --duracao 65 --saida entrega.csv
 * ========================================================================== */

#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <time.h>
#include <unistd.h>
#include <signal.h>
#include <getopt.h>
#include <errno.h>
#include <sys/socket.h>
#include <netinet/in.h>

typedef struct { uint64_t seq; uint64_t envio_ns; } Pacote;

typedef struct {
    uint64_t seq;
    uint64_t recebido_us;   /* desde o primeiro pacote                      */
    int64_t  latencia_us;   /* recebimento menos envio                      */
    int64_t  jitter_us;     /* variacao de latencia em relacao ao anterior  */
    uint64_t intervalo_us;  /* tempo desde o pacote anterior                */
} Entrega;

static volatile sig_atomic_t parar = 0;
static void ao_sinal(int s) { (void)s; parar = 1; }

static inline uint64_t agora_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}

static void uso(const char *prog) {
    fprintf(stderr,
"Uso: %s [opcoes]\n"
"\n"
"  --porta N       porta UDP de escuta (padrao 9000)\n"
"  --duracao N     tempo maximo de escuta em segundos (padrao 70)\n"
"  --saida ARQ     arquivo CSV de saida (padrao stdout)\n"
"  --rotulo TXT    identificacao da configuracao, copiada para o CSV\n"
"  --quiet         nao imprime resumo no final\n"
"  --ajuda         esta mensagem\n", prog);
}

int main(int argc, char **argv) {
    int porta = 9000, quiet = 0;
    double duracao_s = 70.0;
    const char *saida = NULL, *rotulo = NULL;

    static struct option opcoes[] = {
        {"porta",   required_argument, 0, 'p'},
        {"duracao", required_argument, 0, 'd'},
        {"saida",   required_argument, 0, 'o'},
        {"rotulo",  required_argument, 0, 'l'},
        {"quiet",   no_argument,       0, 'q'},
        {"ajuda",   no_argument,       0, 'h'},
        {0, 0, 0, 0}
    };
    int op, idx;
    while ((op = getopt_long(argc, argv, "p:d:o:l:qh", opcoes, &idx)) != -1) {
        switch (op) {
            case 'p': porta = atoi(optarg); break;
            case 'd': duracao_s = atof(optarg); break;
            case 'o': saida = optarg; break;
            case 'l': rotulo = optarg; break;
            case 'q': quiet = 1; break;
            case 'h': uso(argv[0]); return 0;
            default:  uso(argv[0]); return 2;
        }
    }

    signal(SIGINT, ao_sinal);
    signal(SIGTERM, ao_sinal);

    int s = socket(AF_INET, SOCK_DGRAM, 0);
    if (s < 0) { perror("socket"); return 1; }

    /* Buffer de recepcao generoso: um estouro de fila do socket viraria
     * "perda de quadro" no resultado sem que o escalonador tivesse culpa. */
    int rcvbuf = 4 * 1024 * 1024;
    setsockopt(s, SOL_SOCKET, SO_RCVBUF, &rcvbuf, sizeof(rcvbuf));

    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_ANY);
    addr.sin_port = htons((uint16_t)porta);
    if (bind(s, (struct sockaddr *)&addr, sizeof(addr)) < 0) { perror("bind"); return 1; }

    /* Timeout curto na recepcao para que o encerramento por tempo ou sinal
     * nao dependa da chegada de mais um pacote. */
    struct timeval tv = { .tv_sec = 0, .tv_usec = 200000 };
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));

    size_t capacidade = 1 << 20;
    Entrega *entregas = calloc(capacidade, sizeof(Entrega));
    if (!entregas) { perror("calloc"); return 1; }

    size_t n = 0, fora_de_ordem = 0;
    uint64_t primeiro_ns = 0, anterior_ns = 0, maior_seq = 0;
    int64_t latencia_anterior = 0;
    const uint64_t limite_ns = agora_ns() + (uint64_t)(duracao_s * 1e9);

    while (!parar && n < capacidade && agora_ns() < limite_ns) {
        Pacote p;
        ssize_t r = recv(s, &p, sizeof(p), 0);
        if (r != (ssize_t)sizeof(p)) {
            if (r < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) continue;
            continue;
        }
        uint64_t agora = agora_ns();
        if (n == 0) { primeiro_ns = agora; anterior_ns = agora; }

        int64_t latencia = (int64_t)agora - (int64_t)p.envio_ns;
        Entrega *e = &entregas[n++];
        e->seq          = p.seq;
        e->recebido_us  = (agora - primeiro_ns) / 1000;
        e->latencia_us  = latencia / 1000;
        e->jitter_us    = (latencia - latencia_anterior) / 1000;
        e->intervalo_us = (agora - anterior_ns) / 1000;

        if (p.seq < maior_seq) fora_de_ordem++;
        if (p.seq > maior_seq) maior_seq = p.seq;
        latencia_anterior = latencia;
        anterior_ns = agora;
    }

    uint64_t esperados = n ? maior_seq + 1 : 0;
    uint64_t perdidos  = esperados > n ? esperados - n : 0;

    FILE *f = saida ? fopen(saida, "w") : stdout;
    if (!f) { perror("fopen"); return 1; }
    fprintf(f, "# gerador=cgclient\n");
    fprintf(f, "# rotulo=%s\n", rotulo ? rotulo : "");
    fprintf(f, "# porta=%d\n", porta);
    fprintf(f, "# recebidos=%zu\n", n);
    fprintf(f, "# esperados=%llu\n", (unsigned long long)esperados);
    fprintf(f, "# perdidos=%llu\n", (unsigned long long)perdidos);
    fprintf(f, "# fora_de_ordem=%zu\n", fora_de_ordem);
    fprintf(f, "# relogio=CLOCK_MONOTONIC compartilhado (latencia valida apenas na mesma maquina)\n");
    fprintf(f, "seq,recebido_us,latencia_us,jitter_us,intervalo_us\n");
    for (size_t i = 0; i < n; i++)
        fprintf(f, "%llu,%llu,%lld,%lld,%llu\n",
                (unsigned long long)entregas[i].seq,
                (unsigned long long)entregas[i].recebido_us,
                (long long)entregas[i].latencia_us,
                (long long)entregas[i].jitter_us,
                (unsigned long long)entregas[i].intervalo_us);
    if (saida) fclose(f);

    if (!quiet)
        fprintf(stderr, "cgclient: %zu pacotes recebidos, %llu perdidos (%.2f%%), "
                        "%zu fora de ordem\n",
                n, (unsigned long long)perdidos,
                esperados ? 100.0 * (double)perdidos / (double)esperados : 0.0,
                fora_de_ordem);

    free(entregas);
    close(s);
    return 0;
}
