# Relatório da rodada `20261019-020425__piloto__g8885ce9__c9f9db5a7`

Ambiente: 13th Gen Intel(R) Core(TM) i5-13450HX | kernel 7.2.11-100.fc43.x86_64 | governor 
indisponivel | turbo on

## Latência de quadro por configuração

| Configuração | Repetições | Média (ms) | p95 (ms) | p99 (ms) | Espera na runqueue (ms/quadro) | Prazos perdidos (%) |
|---|---:|---:|---:|---:|---:|---:|
| baseline, sem carga | 3 | 10.37 | 10.76 | 11.09 | 0.000 | 0.0 |
| afinidade, 2 concorrentes | 3 | 10.26 | 10.71 | 10.96 | 0.001 | 0.0 |
| cpu_max, 2 concorrentes | 3 | 10.30 | 10.74 | 10.89 | 0.000 | 0.0 |
| cpu_weight, 2 concorrentes | 3 | 10.28 | 10.72 | 11.01 | 0.001 | 0.0 |
| isolamento, 2 concorrentes | 3 | 10.30 | 10.73 | 11.08 | 0.002 | 0.0 |
| nenhuma, 2 concorrentes | 3 | 10.26 | 10.68 | 10.86 | 0.001 | 0.0 |
| prioridade, 2 concorrentes | 3 | 10.24 | 10.64 | 10.89 | 0.000 | 0.0 |
| afinidade, 4 concorrentes | 3 | 18.70 | 19.49 | 20.39 | 9.093 | 99.9 |
| cpu_max, 4 concorrentes | 3 | 12.90 | 17.40 | 18.83 | 2.852 | 7.9 |
| cpu_weight, 4 concorrentes | 3 | 9.95 | 11.37 | 12.43 | 0.149 | 0.0 |
| isolamento, 4 concorrentes | 3 | 10.24 | 10.71 | 11.06 | 0.000 | 0.0 |
| nenhuma, 4 concorrentes | 3 | 18.69 | 19.47 | 20.46 | 9.067 | 99.9 |
| prioridade, 4 concorrentes | 3 | 9.60 | 9.75 | 10.62 | 0.000 | 0.0 |
| afinidade, 8 concorrentes | 3 | 23.50 | 26.84 | 27.93 | 13.904 | 99.9 |
| cpu_max, 8 concorrentes | 3 | 11.81 | 14.97 | 17.06 | 1.793 | 1.8 |
| cpu_weight, 8 concorrentes | 3 | 9.96 | 11.24 | 12.58 | 0.111 | 0.0 |
| isolamento, 8 concorrentes | 3 | 10.29 | 10.74 | 10.93 | 0.000 | 0.0 |
| nenhuma, 8 concorrentes | 3 | 25.48 | 27.18 | 28.64 | 15.879 | 99.9 |
| prioridade, 8 concorrentes | 3 | 9.66 | 9.99 | 10.44 | 0.000 | 0.0 |

## Leitura

- A contenção elevou o p99 da latência de quadro de 11.09 ms para 28.64 ms, uma variação de 158%.
- A média foi de 10.37 ms para 25.48 ms (146%). Se a variação do p99 for maior que a da média, a contenção afeta a cauda mais do que o caso típico, que é o comportamento esperado pela hipótese.
- A mitigação mais eficaz foi `prioridade`, com p99 de 10.44 ms, recuperando 104% da degradação em relação ao baseline.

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
