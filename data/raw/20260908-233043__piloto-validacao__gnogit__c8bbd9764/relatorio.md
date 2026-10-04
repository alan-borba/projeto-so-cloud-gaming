# Relatório da rodada `20260908-233043__piloto-validacao__gnogit__c8bbd9764`

Ambiente: 13th Gen Intel(R) Core(TM) i5-13450HX | kernel 7.1.10-100.fc43.x86_64 | governor powersave | turbo on

## Tempo de quadro por configuração

| Configuração | Repetições | Média (ms) | p95 (ms) | p99 (ms) | Espera na runqueue (ms/quadro) | Prazos perdidos (%) |
|---|---:|---:|---:|---:|---:|---:|
| baseline, sem carga | 3 | 16.67 | 16.76 | 16.78 | 0.012 | 0.0 |
| cpu_weight, 4 concorrentes | 3 | 16.67 | 16.68 | 16.76 | 0.102 | 0.0 |
| isolamento, 4 concorrentes | 3 | 16.67 | 16.76 | 16.78 | 0.052 | 0.3 |
| nenhuma, 4 concorrentes | 3 | 16.68 | 19.46 | 20.58 | 5.069 | 32.1 |

## Leitura

- A contenção elevou o p99 do tempo de quadro de 16.78 ms para 20.58 ms, uma variação de 23%.
- A média foi de 16.67 ms para 16.68 ms (0%). Se a variação do p99 for maior que a da média, a contenção afeta a cauda mais do que o caso típico, que é o comportamento esperado pela hipótese.
- A mitigação mais eficaz foi `cpu_weight`, com p99 de 16.76 ms, recuperando 101% da degradação em relação ao baseline.

## Estabilidade do ambiente durante a coleta

- `temp_pkg_c_media`: 96.6
- `temp_pkg_c_min`: 77.0
- `temp_pkg_c_max`: 100.0
- `temp_pkg_c_amplitude`: 23.0
- `freq_mhz_media`: 3337.0
- `freq_mhz_min`: 893.0
- `freq_mhz_max`: 3998.0
- `freq_mhz_amplitude`: 3105.0

Amplitude grande de temperatura ou de frequência indica que parte da variação observada é deriva do hospedeiro, e não efeito do tratamento. Nesse caso, aumente o resfriamento entre repetições em `config/experimento.yaml`.

## Arquivos gerados

- `ecdf-frame-time-contencao-4.pdf`
- `ecdf-frame-time-contencao-4.png`
- `percentis-frame-time.pdf`
- `percentis-frame-time.png`
- `serie-temporal-frame-time.pdf`
- `serie-temporal-frame-time.png`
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
