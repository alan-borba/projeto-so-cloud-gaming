/* ==========================================================================
 * cgserver.c - servidor sintetico de Cloud Gaming com instrumentacao por quadro.
 *
 * Modela o laco de um servidor de jogo em nuvem: a cada periodo de quadro
 * executa uma etapa de renderizacao e uma de codificacao, opcionalmente envia
 * o quadro por UDP, e dorme ate o proximo prazo absoluto. O objetivo nao e
 * renderizar de verdade, e sim reproduzir a estrutura temporal do problema:
 * trabalho de duracao conhecida que precisa caber dentro de um prazo rigido.
 *
 * O que torna este programa util para o experimento e a instrumentacao. Para
 * cada quadro ele registra, alem do frame time:
 *
 *   - tempo de espera na runqueue, lido de /proc/self/schedstat, que e o
 *     mecanismo pelo qual a contencao de CPU vira latencia da aplicacao;
 *   - trocas de contexto involuntarias, de getrusage, que contam quantas
 *     vezes o escalonador tirou o processo da CPU no meio do quadro;
 *   - a CPU em que o quadro terminou, que revela migracoes entre nucleos.
 *
 * Sem essas tres colunas o trabalho responderia apenas "a configuracao A foi
 * mais rapida que a B". Com elas e possivel explicar por que.
 *
 * Compilacao:  make -C scripts/workload
 * Exemplo:     cgserver --fps 60 --trabalho-ms 10 --duracao 60 --saida quadros.csv
 * ========================================================================== */

#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <errno.h>
#include <time.h>
#include <fcntl.h>
#include <unistd.h>
#include <signal.h>
#include <getopt.h>
#include <sched.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>

/* -------------------------------------------------------------------------
 * Parametros e estado
 * ------------------------------------------------------------------------- */
typedef struct {
    double   fps;              /* taxa de quadros alvo                       */
    double   trabalho_ms;      /* custo de CPU por quadro (render + encode)  */
    double   fracao_render;    /* parcela do trabalho gasta em renderizacao  */
    double   duracao_s;        /* duracao da medicao                         */
    double   aquecimento_s;    /* periodo inicial descartado na analise      */
    size_t   buffer_kib;       /* conjunto de trabalho da etapa de render    */
    const char *saida;         /* arquivo CSV de saida                       */
    const char *destino;       /* host:porta para envio UDP, opcional        */
    const char *rotulo;        /* identificacao da configuracao no CSV       */
    uint64_t iteracoes_render; /* fixadas por uma calibracao anterior         */
    uint64_t iteracoes_encode;
    int      tem_iteracoes;
    int      somente_calibrar;
    int      quiet;
} Config;

typedef struct {
    uint64_t seq;
    uint64_t t_inicio_us;      /* desde o inicio da medicao                  */
    uint64_t frame_time_us;    /* intervalo real entre inicios de quadro     */
    uint64_t render_us;
    uint64_t encode_us;
    uint64_t trabalho_us;      /* render + encode                            */
    int64_t  folga_us;         /* prazo - fim do trabalho; negativo = estouro*/
    uint64_t espera_runqueue_us; /* delta de /proc/self/schedstat            */
    uint64_t exec_cpu_us;        /* delta de tempo em CPU, do mesmo arquivo  */
    uint32_t ctx_involuntario;   /* delta de ru_nivcsw                       */
    uint32_t ctx_voluntario;     /* delta de ru_nvcsw                        */
    int32_t  cpu;                /* CPU em que o quadro terminou             */
    uint32_t descartados;        /* slots pulados para voltar ao relogio     */
    uint8_t  perdeu_prazo;
    uint8_t  aquecimento;
} Quadro;

static volatile sig_atomic_t parar = 0;
static void ao_sinal(int s) { (void)s; parar = 1; }

/* -------------------------------------------------------------------------
 * Relogio
 * ------------------------------------------------------------------------- */
static inline uint64_t agora_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}

static inline void ns_para_timespec(uint64_t ns, struct timespec *ts) {
    ts->tv_sec  = (time_t)(ns / 1000000000ULL);
    ts->tv_nsec = (long)(ns % 1000000000ULL);
}

/* -------------------------------------------------------------------------
 * Leitura de /proc/self/schedstat
 *
 * O arquivo tem tres campos: tempo total em CPU, tempo total esperando na
 * runqueue e numero de fatias de tempo, todos em nanossegundos os dois
 * primeiros. O segundo campo existe quando o kernel foi compilado com
 * CONFIG_SCHED_INFO. Sua progressao sob disputa e validada no piloto; o
 * sysctl kernel.sched_schedstats nao e requisito para este campo por tarefa.
 *
 * O descritor fica aberto e a leitura usa pread para evitar o custo de abrir
 * o arquivo a cada quadro.
 * ------------------------------------------------------------------------- */
static int fd_schedstat = -1;

static void schedstat_abrir(void) {
    fd_schedstat = open("/proc/self/schedstat", O_RDONLY);
}

static void schedstat_ler(uint64_t *exec_ns, uint64_t *espera_ns) {
    char buf[128];
    *exec_ns = 0; *espera_ns = 0;
    if (fd_schedstat < 0) return;
    ssize_t n = pread(fd_schedstat, buf, sizeof(buf) - 1, 0);
    if (n <= 0) return;
    buf[n] = '\0';
    unsigned long long a = 0, b = 0;
    if (sscanf(buf, "%llu %llu", &a, &b) == 2) { *exec_ns = a; *espera_ns = b; }
}

/* -------------------------------------------------------------------------
 * Etapas de trabalho
 *
 * render_kernel percorre um buffer de tamanho configuravel somando e
 * embaralhando bytes. O acesso a memoria e sequencial e o buffer costuma ser
 * maior que a L2, o que aproxima o comportamento de cache de um rasterizador.
 *
 * encode_kernel faz aritmetica inteira sobre blocos 16x16 do mesmo buffer,
 * imitando o custo de estimacao de movimento de um codificador de video.
 *
 * Ambos devolvem um valor que e acumulado em uma variavel volatile para que o
 * compilador nao elimine o laco.
 * ------------------------------------------------------------------------- */
static uint8_t *buffer = NULL;
static size_t   buffer_bytes = 0;
static volatile uint64_t sumidouro = 0;

static uint64_t render_kernel(uint64_t iteracoes) {
    uint64_t acc = 0;
    for (uint64_t it = 0; it < iteracoes; it++) {
        for (size_t i = 0; i < buffer_bytes; i += 64) {
            acc += buffer[i];
            buffer[i] = (uint8_t)(buffer[i] * 31u + 7u + (uint8_t)it);
        }
    }
    return acc;
}

static uint64_t encode_kernel(uint64_t iteracoes) {
    uint64_t acc = 0;
    const size_t bloco = 256;                     /* 16x16 pixels            */
    for (uint64_t it = 0; it < iteracoes; it++) {
        for (size_t b = 0; b + bloco < buffer_bytes; b += bloco) {
            uint32_t sad = 0;
            for (size_t i = 0; i < bloco; i += 4) {
                int d = (int)buffer[b + i] - (int)buffer[b + i + 1];
                sad += (uint32_t)(d < 0 ? -d : d);
            }
            acc += sad;
        }
    }
    return acc;
}

/* Calibra quantas iteracoes de um kernel custam alvo_ms milissegundos.
 * A calibracao roda no inicio do processo, ja com a afinidade e o cgroup
 * aplicados, entao reflete a CPU em que o servidor vai de fato executar. */
static uint64_t calibrar(uint64_t (*kernel)(uint64_t), double alvo_ms) {
    if (alvo_ms <= 0.0) return 0;
    uint64_t it = 1;
    double medido_ms = 0.0;
    for (int tentativa = 0; tentativa < 40; tentativa++) {
        uint64_t t0 = agora_ns();
        sumidouro += kernel(it);
        uint64_t t1 = agora_ns();
        medido_ms = (double)(t1 - t0) / 1e6;
        if (medido_ms >= alvo_ms * 0.9) break;
        if (medido_ms < 0.05) { it *= 8; continue; }
        double fator = alvo_ms / medido_ms;
        uint64_t proximo = (uint64_t)((double)it * fator);
        it = proximo > it ? proximo : it + 1;
    }
    /* Refina com a mediana de tres medicoes para reduzir o efeito de um
     * quadro azarado durante a calibracao. */
    double amostras[3];
    for (int i = 0; i < 3; i++) {
        uint64_t t0 = agora_ns();
        sumidouro += kernel(it);
        amostras[i] = (double)(agora_ns() - t0) / 1e6;
    }
    for (int i = 0; i < 2; i++)
        for (int j = i + 1; j < 3; j++)
            if (amostras[j] < amostras[i]) { double t = amostras[i]; amostras[i] = amostras[j]; amostras[j] = t; }
    if (amostras[1] > 0.01) {
        double fator = alvo_ms / amostras[1];
        uint64_t ajustado = (uint64_t)((double)it * fator);
        if (ajustado > 0) it = ajustado;
    }
    return it;
}

/* -------------------------------------------------------------------------
 * Envio UDP opcional, para medir latencia fim a fim com cgclient
 * ------------------------------------------------------------------------- */
typedef struct { uint64_t seq; uint64_t envio_ns; } Pacote;

static int  sock_udp = -1;
static struct sockaddr_in endereco_destino;

static int udp_preparar(const char *destino) {
    char copia[256];
    snprintf(copia, sizeof(copia), "%s", destino);
    char *sep = strrchr(copia, ':');
    if (!sep) { fprintf(stderr, "destino invalido, use host:porta\n"); return -1; }
    *sep = '\0';
    sock_udp = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock_udp < 0) { perror("socket"); return -1; }
    memset(&endereco_destino, 0, sizeof(endereco_destino));
    endereco_destino.sin_family = AF_INET;
    endereco_destino.sin_port   = htons((uint16_t)atoi(sep + 1));
    if (inet_pton(AF_INET, copia, &endereco_destino.sin_addr) != 1) {
        fprintf(stderr, "endereco invalido: %s\n", copia); return -1;
    }
    return 0;
}

/* -------------------------------------------------------------------------
 * Saida
 * ------------------------------------------------------------------------- */
static void gravar_csv(const Config *c, const Quadro *q, size_t n,
                       uint64_t it_render, uint64_t it_encode,
                       double render_calib_ms, double encode_calib_ms) {
    FILE *f = c->saida ? fopen(c->saida, "w") : stdout;
    if (!f) { perror("fopen"); exit(1); }

    /* Cabecalho em comentario: tudo que a analise precisa saber sobre como
     * este arquivo foi produzido viaja junto com ele. */
    fprintf(f, "# gerador=cgserver\n");
    fprintf(f, "# rotulo=%s\n", c->rotulo ? c->rotulo : "");
    fprintf(f, "# pid=%d\n", (int)getpid());
    fprintf(f, "# fps_alvo=%.3f\n", c->fps);
    fprintf(f, "# periodo_us=%.1f\n", 1e6 / c->fps);
    fprintf(f, "# trabalho_ms_alvo=%.3f\n", c->trabalho_ms);
    fprintf(f, "# fracao_render=%.3f\n", c->fracao_render);
    fprintf(f, "# buffer_kib=%zu\n", c->buffer_kib);
    fprintf(f, "# iteracoes_render=%llu\n", (unsigned long long)it_render);
    fprintf(f, "# iteracoes_encode=%llu\n", (unsigned long long)it_encode);
    fprintf(f, "# calib_render_ms=%.4f\n", render_calib_ms);
    fprintf(f, "# calib_encode_ms=%.4f\n", encode_calib_ms);
    fprintf(f, "# duracao_s=%.1f\n", c->duracao_s);
    fprintf(f, "# aquecimento_s=%.1f\n", c->aquecimento_s);
    fprintf(f, "# quadros=%zu\n", n);

    fprintf(f, "seq,t_inicio_us,frame_time_us,render_us,encode_us,trabalho_us,"
               "folga_us,espera_runqueue_us,exec_cpu_us,ctx_involuntario,"
               "ctx_voluntario,cpu,descartados,perdeu_prazo,aquecimento\n");
    for (size_t i = 0; i < n; i++) {
        fprintf(f, "%llu,%llu,%llu,%llu,%llu,%llu,%lld,%llu,%llu,%u,%u,%d,%u,%u,%u\n",
                (unsigned long long)q[i].seq,
                (unsigned long long)q[i].t_inicio_us,
                (unsigned long long)q[i].frame_time_us,
                (unsigned long long)q[i].render_us,
                (unsigned long long)q[i].encode_us,
                (unsigned long long)q[i].trabalho_us,
                (long long)q[i].folga_us,
                (unsigned long long)q[i].espera_runqueue_us,
                (unsigned long long)q[i].exec_cpu_us,
                q[i].ctx_involuntario, q[i].ctx_voluntario,
                q[i].cpu, q[i].descartados, q[i].perdeu_prazo, q[i].aquecimento);
    }
    if (c->saida) fclose(f);
}

static void uso(const char *prog) {
    fprintf(stderr,
"Uso: %s [opcoes]\n"
"\n"
"  --fps N            taxa de quadros alvo (padrao 60)\n"
"  --trabalho-ms N    custo de CPU por quadro em ms (padrao 10)\n"
"  --fracao-render N  parcela do trabalho em renderizacao, 0 a 1 (padrao 0.6)\n"
"  --duracao N        duracao da medicao em segundos (padrao 60)\n"
"  --aquecimento N    segundos iniciais marcados como aquecimento (padrao 5)\n"
"  --buffer-kib N     conjunto de trabalho da renderizacao (padrao 4096)\n"
"  --saida ARQ        arquivo CSV de saida (padrao stdout)\n"
"  --destino H:P      envia um pacote UDP por quadro para o cgclient\n"
"  --rotulo TXT       identificacao da configuracao, copiada para o CSV\n"
"  --iteracoes-render N  usa N iteracoes, sem recalibrar por execucao\n"
"  --iteracoes-encode N  usa N iteracoes, sem recalibrar por execucao\n"
"  --calibrar         calibra uma vez, escreve JSON em stdout e encerra\n"
"  --quiet            nao imprime resumo no final\n"
"  --ajuda            esta mensagem\n", prog);
}

int main(int argc, char **argv) {
    Config c = { .fps = 60.0, .trabalho_ms = 10.0, .fracao_render = 0.6,
                 .duracao_s = 60.0, .aquecimento_s = 5.0, .buffer_kib = 4096,
                 .saida = NULL, .destino = NULL, .rotulo = NULL,
                 .iteracoes_render = 0, .iteracoes_encode = 0,
                 .tem_iteracoes = 0, .somente_calibrar = 0, .quiet = 0 };

    int recebeu_render = 0, recebeu_encode = 0;

    static struct option opcoes[] = {
        {"fps",           required_argument, 0, 'f'},
        {"trabalho-ms",   required_argument, 0, 't'},
        {"fracao-render", required_argument, 0, 'r'},
        {"duracao",       required_argument, 0, 'd'},
        {"aquecimento",   required_argument, 0, 'a'},
        {"buffer-kib",    required_argument, 0, 'b'},
        {"saida",         required_argument, 0, 'o'},
        {"destino",       required_argument, 0, 'D'},
        {"rotulo",        required_argument, 0, 'l'},
        {"iteracoes-render", required_argument, 0, 1000},
        {"iteracoes-encode", required_argument, 0, 1001},
        {"calibrar",      no_argument,       0, 1002},
        {"quiet",         no_argument,       0, 'q'},
        {"ajuda",         no_argument,       0, 'h'},
        {0, 0, 0, 0}
    };
    int op, idx;
    while ((op = getopt_long(argc, argv, "f:t:r:d:a:b:o:D:l:qh", opcoes, &idx)) != -1) {
        switch (op) {
            case 'f': c.fps = atof(optarg); break;
            case 't': c.trabalho_ms = atof(optarg); break;
            case 'r': c.fracao_render = atof(optarg); break;
            case 'd': c.duracao_s = atof(optarg); break;
            case 'a': c.aquecimento_s = atof(optarg); break;
            case 'b': c.buffer_kib = (size_t)strtoul(optarg, NULL, 10); break;
            case 'o': c.saida = optarg; break;
            case 'D': c.destino = optarg; break;
            case 'l': c.rotulo = optarg; break;
            case 1000: c.iteracoes_render = strtoull(optarg, NULL, 10); recebeu_render = 1; break;
            case 1001: c.iteracoes_encode = strtoull(optarg, NULL, 10); recebeu_encode = 1; break;
            case 1002: c.somente_calibrar = 1; break;
            case 'q': c.quiet = 1; break;
            case 'h': uso(argv[0]); return 0;
            default:  uso(argv[0]); return 2;
        }
    }
    if (c.fps <= 0 || c.duracao_s <= 0) { uso(argv[0]); return 2; }
    if (recebeu_render != recebeu_encode) {
        fprintf(stderr, "forneca --iteracoes-render e --iteracoes-encode juntos\n");
        return 2;
    }
    c.tem_iteracoes = recebeu_render && recebeu_encode;
    if (c.fracao_render < 0.0) c.fracao_render = 0.0;
    if (c.fracao_render > 1.0) c.fracao_render = 1.0;

    signal(SIGINT,  ao_sinal);
    signal(SIGTERM, ao_sinal);

    buffer_bytes = c.buffer_kib * 1024;
    buffer = malloc(buffer_bytes);
    if (!buffer) { perror("malloc"); return 1; }
    for (size_t i = 0; i < buffer_bytes; i++) buffer[i] = (uint8_t)(i * 131u);

    /* Calibracao ---------------------------------------------------------- */
    double alvo_render = c.trabalho_ms * c.fracao_render;
    double alvo_encode = c.trabalho_ms - alvo_render;
    uint64_t it_render = c.tem_iteracoes ? c.iteracoes_render : calibrar(render_kernel, alvo_render);
    uint64_t it_encode = c.tem_iteracoes ? c.iteracoes_encode : calibrar(encode_kernel, alvo_encode);

    uint64_t t0 = agora_ns();
    sumidouro += render_kernel(it_render);
    double calib_render_ms = (double)(agora_ns() - t0) / 1e6;
    t0 = agora_ns();
    sumidouro += encode_kernel(it_encode);
    double calib_encode_ms = (double)(agora_ns() - t0) / 1e6;

    if (c.somente_calibrar) {
        printf("{\"iteracoes_render\":%llu,\"iteracoes_encode\":%llu,"
               "\"render_ms_medido\":%.6f,\"encode_ms_medido\":%.6f,"
               "\"trabalho_ms_alvo\":%.6f,\"fracao_render\":%.6f}\n",
               (unsigned long long)it_render, (unsigned long long)it_encode,
               calib_render_ms, calib_encode_ms, c.trabalho_ms, c.fracao_render);
        free(buffer);
        return 0;
    }

    if (c.destino && udp_preparar(c.destino) != 0) return 1;
    schedstat_abrir();

    if (!c.quiet)
        fprintf(stderr, "cgserver: calibrado em %.2f ms de render (%llu it) e "
                        "%.2f ms de encode (%llu it)\n",
                calib_render_ms, (unsigned long long)it_render,
                calib_encode_ms, (unsigned long long)it_encode);

    /* Laco principal ------------------------------------------------------ */
    const uint64_t periodo_ns = (uint64_t)(1e9 / c.fps);
    const double   total_s    = c.duracao_s + c.aquecimento_s;
    size_t capacidade = (size_t)(total_s * c.fps) + 64;
    Quadro *quadros = calloc(capacidade, sizeof(Quadro));
    if (!quadros) { perror("calloc"); return 1; }

    struct rusage ru;
    uint64_t exec_ant = 0, espera_ant = 0;
    schedstat_ler(&exec_ant, &espera_ant);
    getrusage(RUSAGE_SELF, &ru);
    long nvcsw_ant = ru.ru_nvcsw, nivcsw_ant = ru.ru_nivcsw;

    const uint64_t inicio_ns = agora_ns();
    uint64_t inicio_anterior = inicio_ns;
    size_t n = 0;

    uint64_t seq = 0;
    while (!parar && n < capacidade) {
        const uint64_t prazo_ns = inicio_ns + (seq + 1) * periodo_ns;
        const uint64_t t_inicio = agora_ns();
        if ((double)(t_inicio - inicio_ns) / 1e9 >= total_s) break;

        uint64_t ta = agora_ns();
        sumidouro += render_kernel(it_render);
        uint64_t tb = agora_ns();
        sumidouro += encode_kernel(it_encode);
        uint64_t tc = agora_ns();

        if (sock_udp >= 0) {
            Pacote p = { .seq = seq, .envio_ns = tc };
            sendto(sock_udp, &p, sizeof(p), MSG_DONTWAIT,
                   (struct sockaddr *)&endereco_destino, sizeof(endereco_destino));
        }

        uint64_t exec_ns = 0, espera_ns = 0;
        schedstat_ler(&exec_ns, &espera_ns);
        getrusage(RUSAGE_SELF, &ru);

        Quadro *q = &quadros[n++];
        q->seq                = seq;
        q->t_inicio_us        = (t_inicio - inicio_ns) / 1000;
        q->frame_time_us      = (t_inicio - inicio_anterior) / 1000;
        q->render_us          = (tb - ta) / 1000;
        q->encode_us          = (tc - tb) / 1000;
        q->trabalho_us        = (tc - ta) / 1000;
        q->folga_us           = ((int64_t)prazo_ns - (int64_t)tc) / 1000;
        q->espera_runqueue_us = espera_ns > espera_ant ? (espera_ns - espera_ant) / 1000 : 0;
        q->exec_cpu_us        = exec_ns   > exec_ant   ? (exec_ns   - exec_ant)   / 1000 : 0;
        q->ctx_voluntario     = (uint32_t)(ru.ru_nvcsw  - nvcsw_ant);
        q->ctx_involuntario   = (uint32_t)(ru.ru_nivcsw - nivcsw_ant);
        q->cpu                = sched_getcpu();
        q->descartados        = 0;
        q->perdeu_prazo       = (tc > prazo_ns) ? 1 : 0;
        q->aquecimento        = ((double)(t_inicio - inicio_ns) / 1e9 < c.aquecimento_s) ? 1 : 0;

        inicio_anterior = t_inicio;
        exec_ant = exec_ns; espera_ant = espera_ns;
        nvcsw_ant = ru.ru_nvcsw; nivcsw_ant = ru.ru_nivcsw;

        /* Mantem uma grade temporal absoluta. Se o trabalho termina depois
         * do prazo, descarta todos os slots que ja nao podem ser exibidos e
         * espera o primeiro slot futuro. Assim um atraso nao vira uma rajada
         * artificial de quadros tentando "recuperar" tempo perdido. */
        uint64_t proxima_seq = seq + 1;
        uint64_t acordar_ns = prazo_ns;
        if (tc > prazo_ns) {
            proxima_seq = (tc - inicio_ns) / periodo_ns + 1;
            q->descartados = (uint32_t)(proxima_seq - (seq + 1));
            acordar_ns = inicio_ns + proxima_seq * periodo_ns;
        }
        if (agora_ns() < acordar_ns) {
            struct timespec ate; ns_para_timespec(acordar_ns, &ate);
            while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &ate, NULL) == EINTR && !parar) { }
        }
        seq = proxima_seq;
    }

    gravar_csv(&c, quadros, n, it_render, it_encode, calib_render_ms, calib_encode_ms);

    if (!c.quiet) {
        size_t perdidos = 0, descartados = 0, medidos = 0;
        double soma_ft = 0;
        for (size_t i = 0; i < n; i++) {
            if (quadros[i].aquecimento) continue;
            medidos++; soma_ft += (double)quadros[i].frame_time_us;
            perdidos += quadros[i].perdeu_prazo;
            descartados += quadros[i].descartados;
        }
        fprintf(stderr, "cgserver: %zu quadros medidos, frame time medio %.2f ms, "
                        "%zu prazos perdidos (%.2f%%), %zu slots descartados\n",
                medidos, medidos ? soma_ft / medidos / 1000.0 : 0.0,
                perdidos, medidos ? 100.0 * (double)perdidos / (double)medidos : 0.0,
                descartados);
    }

    free(quadros); free(buffer);
    if (sock_udp >= 0) close(sock_udp);
    if (fd_schedstat >= 0) close(fd_schedstat);
    return 0;
}
