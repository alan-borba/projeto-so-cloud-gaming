# Perfis de mitigação

Cada arquivo descreve os parâmetros de um mecanismo de isolamento aplicado
pelo `scripts/lib/isolamento.sh`. Os nomes das chaves viram variáveis de
ambiente em maiúsculas quando o driver monta a execução.

As CPUs (`CPUS_SERVIDOR`, `CPUS_CARGA`) não são fixadas aqui: elas dependem da
topologia da máquina e são resolvidas em tempo de execução a partir de
`workload.cpus` e `carga.cpus` no `experimento.yaml`. Assim o mesmo perfil vale
em outro hospedeiro, o que importa porque a execução definitiva pode acontecer
dentro de uma máquina virtual.

Formato: `chave: valor`, um por linha, lido por `yaml_valor()`.
