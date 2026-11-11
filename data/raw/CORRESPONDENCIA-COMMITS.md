# Correspondência de commits

Em 10/11/2026 o histórico do repositório foi reescrito: mensagens de commit
foram ajustadas e documentos internos de coordenação do 3º Entregável foram
removidos de todas as versões. O conteúdo de código, configuração e dados não
mudou.

Os identificadores das rodadas gravadas antes dessa data citam os commits
antigos (por exemplo, `20261019-020425__piloto__g8885ce9__c9f9db5a7` foi
executada com o commit `8885ce9`). A tabela abaixo leva cada commit antigo ao
equivalente atual. O commit `6eb00ac` só acrescentava um documento de
coordenação e deixou de existir; o código dele é o mesmo de `a22d565`.

| Antigo | Atual | Assunto |
|---|---|---|
| `8d63488` | `8d63488` | Estado recebido na passagem de trabalho de 04/10/2026 |
| `bbd847a` | `bbd847a` | Alinha base ao primeiro entregável aprovado |
| `11226ad` | `11226ad` | Gera artefatos do planejamento experimental |
| `fb96677` | `fb96677` | Escreve versão introdutória do artigo |
| `7c94970` | `7c94970` | Gera documento do segundo entregável |
| `e1f7964` | `e1f7964` | Prepara publicação da versão no Overleaf |
| `a13fddf` | `a13fddf` | Documenta entregas e decisões para o grupo |
| `d10ba28` | `d10ba28` | Implementa desenho experimental versao 2 |
| `dfceda9` | `dfceda9` | Cria Overleaf combinado do segundo entregavel |
| `2ac8b68` | `2ac8b68` | Organiza Overleaf combinado por topicos |
| `3a17c30` | `3a17c30` | Remove comentarios internos do Overleaf completo |
| `b842785` | `b842785` | Documenta experimento futuro com multiplas sessoes |
| `33109f2` | `a22d565` | Prepara piloto e materiais do terceiro entregavel |
| `6eb00ac` | — | Documenta envio do bundle ao Alan |
| `340d72e` | `fce497f` | Restaura permissao de execucao dos scripts na VM |
| `cd100c1` | `32dd477` | Corrige o verificador de ambiente quando nao ha sensor de temperatura |
| `9271d47` | `77a8df2` | Corrige o manifesto quando o lscpu nao informa frequencia |
| `b060034` | `d45113a` | Desliga a expansao de variaveis do systemd-run nos perfis de cgroup |
| `2e0c904` | `e1aabe0` | Encerra a carga quando a largada falha |
| `8885ce9` | `b2aef45` | Evita erro de aritmetica na espera pelos PIDs da carga |
| `e2f8387` | `0fae61e` | Adiciona ferramentas para diagnosticar os timers da VM |
| `cc69992` | `e0d8258` | Grava os CSVs do atraso de despertar com fim de linha LF |
| `e7b6e84` | `f1b0be5` | Executa piloto do 3o Entregavel na VM |

## Segunda reescrita, em 11/11/2026

A lista dos processos que mais usaram CPU no hospedeiro durante a coleta
(`hospedeiro/processos.txt`) foi retirada de todas as versões, porque expõe os
programas abertos na máquina pessoal usada na coleta. Ela não entra na análise,
e nenhum outro arquivo mudou. Por isso, os commits a partir do aceite do 4º
Entregável ganharam novos identificadores. A rodada definitiva,
`20261110-212011__definitiva__g5661a1b__c2b626895`, foi executada com o commit
`5661a1b`, hoje `c188948`. A rodada de aceite (`ge28b397`) e todas as
anteriores citam commits que não mudaram.

| Antigo | Atual | Assunto |
|---|---|---|
| `5661a1b` | `c188948` | Testes de aceite do 4o Entregavel: 16 de 16 criterios |
| `16bf26f` | `6b1c54f` | Gera os resultados da coleta definitiva |
| `4146e32` | `138920b` | Atualiza ambiente, desenho e arquitetura para a coleta definitiva |
| `072122a` | `9053c69` | Monta o artigo completo para o 4o Entregavel |
| `454e8b4` | `0b65cb9` | Documenta a coleta na VM e a geracao dos resultados |
| `1507205` | `90464b8` | Rascunho da discussao e das conclusoes |
| `c8f5eef` | `ff1b0e2` | Enxuga metodologia e fundamentacao e ajusta a posicao dos floats |
| `b939743` | `e3d056b` | Junta as tabelas de ambiente e de desenho lado a lado |
| `d9ebed7` | `7acb310` | Dados da rodada definitiva (190 execucoes) |
| `c6eb258` | `2d187bd` | Registra a fatia do escalonador lida no convidado apos a coleta |
| `a89745b` | `e8b8434` | Junta desempenho e mecanismo numa tabela e gera macros de espera por quadro |
| `5fb98f2` | `339a7d1` | Resultados processados da rodada definitiva |
| `b87d710` | `5aa55d3` | Escreve resultados, discussao e conclusoes com os dados definitivos |
| `c63b731` | `a4005f2` | Tira do log da coleta as falhas esperadas das sondagens |
| `c8150b2` | `1017408` | Empacota para o Overleaf os arquivos que o main.tex usa |
| `e5e7697` | `e10946c` | Atualiza os READMEs com a rodada definitiva e o pacote do Overleaf |
| `38419ce` | `b84a682` | Deixa a lista de processos do hospedeiro fora do repositorio |
