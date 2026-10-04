# 2º Entregável — Projeto Experimental

## Checklist do enunciado

- [x] arquitetura do ambiente experimental
- [x] hardware e software
- [x] fatores e configurações comparados
- [x] workloads
- [x] métricas
- [x] ferramentas de medição
- [x] quantidade de repetições
- [x] procedimento experimental
- [x] Introdução, Fundamentação Teórica e Metodologia prontas localmente
- [ ] publicar e conferir a versão no projeto do professor no Overleaf

## Arquivos

| Arquivo | Uso |
|---|---|
| `entregavel2.md` | fonte legível, gerada do desenho |
| `entregavel2.html` | fonte A4 usada para impressão |
| `entregavel2.pdf` | documento de duas páginas para submissão |
| `GUIA-DO-GRUPO.md` | guia de revisão e apresentação |
| `PASSO-A-PASSO-OVERLEAF.md` | publicação e conferência no projeto do professor |
| `../../article-overleaf.zip` | pacote gerado por `make overleaf` |

Os oito itens aparecem na ordem do enunciado. O PDF não contém cabeçalho nem
rodapé de navegador e seus valores vêm de `config/experimento.yaml` e
`config/vm.yaml`.

## Regeneração

```bash
make entregavel2
```

Depois, imprima `entregavel2.html` em PDF sem cabeçalhos e rodapés. No Windows,
o Chrome ou Edge em modo headless pode ser usado com `--no-pdf-header-footer`.
