# Relatório da rodada `20261019-011838__piloto__g8885ce9__c9f9db5a7`

Ambiente: 13th Gen Intel(R) Core(TM) i5-13450HX | kernel 7.2.11-100.fc43.x86_64 | governor 
indisponivel | turbo on

## Latência de quadro por configuração

| Configuração | Repetições | Média (ms) | p95 (ms) | p99 (ms) | Espera na runqueue (ms/quadro) | Prazos perdidos (%) |
|---|---:|---:|---:|---:|---:|---:|
| baseline, sem carga | 3 | 30.67 | 139.26 | 179.30 | 0.042 | 24.0 |
| afinidade, 2 concorrentes | 3 | 19.91 | 61.85 | 106.82 | 0.077 | 17.7 |
| cpu_max, 2 concorrentes | 3 | 27.55 | 105.73 | 139.32 | 0.014 | 24.1 |
| cpu_weight, 2 concorrentes | 3 | 25.64 | 100.17 | 141.83 | 0.082 | 26.6 |
| isolamento, 2 concorrentes | 3 | 34.44 | 149.55 | 213.28 | 0.142 | 40.1 |
| nenhuma, 2 concorrentes | 3 | 30.66 | 141.09 | 168.85 | 0.064 | 32.9 |
| prioridade, 2 concorrentes | 3 | 35.72 | 153.28 | 177.91 | 0.041 | 42.6 |
| afinidade, 4 concorrentes | 3 | 56.18 | 219.53 | 408.26 | 33.256 | 63.2 |
| cpu_max, 4 concorrentes | 3 | 36.54 | 133.18 | 224.18 | 4.471 | 49.1 |
| cpu_weight, 4 concorrentes | 3 | 41.29 | 165.08 | 357.26 | 0.777 | 46.0 |
| isolamento, 4 concorrentes | 3 | 29.52 | 140.20 | 169.86 | 0.008 | 24.4 |
| nenhuma, 4 concorrentes | 3 | 49.92 | 174.56 | 283.11 | 27.569 | 62.5 |
| prioridade, 4 concorrentes | 3 | 49.48 | 166.75 | 466.48 | 0.011 | 50.4 |
| afinidade, 8 concorrentes | 3 | 86.36 | 254.90 | 630.11 | 64.320 | 80.8 |
| cpu_max, 8 concorrentes | 3 | 28.49 | 100.63 | 186.39 | 3.925 | 40.1 |
| cpu_weight, 8 concorrentes | 3 | 33.78 | 152.62 | 179.37 | 0.290 | 44.5 |
| isolamento, 8 concorrentes | 3 | 18.66 | 60.11 | 145.81 | 0.005 | 12.1 |
| nenhuma, 8 concorrentes | 3 | 65.53 | 197.80 | 367.24 | 44.361 | 72.9 |
| prioridade, 8 concorrentes | 3 | 43.51 | 169.01 | 296.73 | 0.024 | 49.1 |

## Leitura

- A contenção elevou o p99 da latência de quadro de 179.30 ms para 367.24 ms, uma variação de 105%.
- A média foi de 30.67 ms para 65.53 ms (114%). Se a variação do p99 for maior que a da média, a contenção afeta a cauda mais do que o caso típico, que é o comportamento esperado pela hipótese.
- A mitigação mais eficaz foi `afinidade`, com p99 de 106.82 ms, recuperando 139% da degradação em relação ao baseline.

## Estabilidade do ambiente durante a coleta

- `temp_pkg_c_media`: 0.0
- `temp_pkg_c_min`: 0.0
- `temp_pkg_c_max`: 0.0
- `temp_pkg_c_amplitude`: 0.0
- `freq_mhz_media`: 0.0
- `freq_mhz_min`: 0.0
- `freq_mhz_max`: 0.0
- `freq_mhz_amplitude`: 0.0

Amplitude grande de temperatura ou de frequência indica que parte da variação observada é deriva do hospedeiro, e não efeito do tratamento. Nesse caso, aumente o resfriamento entre repetições em `config/experimento.yaml`.

## Arquivos gerados

- `ecdf-latencia-contencao-2.pdf`
- `ecdf-latencia-contencao-2.png`
- `ecdf-latencia-contencao-4.pdf`
- `ecdf-latencia-contencao-4.png`
- `ecdf-latencia-contencao-8.pdf`
- `ecdf-latencia-contencao-8.png`
- `percentis-latencia.pdf`
- `percentis-latencia.png`
- `serie-temporal-latencia.pdf`
- `serie-temporal-latencia.png`
- `espera-runqueue.pdf`
- `espera-runqueue.png`
- `prazos-perdidos.pdf`
- `prazos-perdidos.png`
- `mecanismo-versus-latencia.pdf`
- `mecanismo-versus-latencia.png`
- `pressao-cpu-psi.pdf`
- `pressao-cpu-psi.png`
- `desempenho.tex`
- `mecanismo.tex`
- `ambiente.tex`
- `desenho.tex`
