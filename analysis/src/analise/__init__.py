"""Análise dos dados brutos do experimento de contenção em Cloud Gaming.

Os módulos seguem o caminho que um dado percorre até virar figura no artigo:

    carregar     data/raw/<run_id>/ -> tabelas tidy
    estatistica  tabelas tidy -> média, mediana, percentis, intervalos de confiança
    graficos     tabelas -> figuras em PDF e PNG
    tabelas      tabelas -> LaTeX pronto para \\input{} no artigo

Nenhum número do artigo é digitado à mão: tudo sai daqui.

Os submódulos não são importados aqui de propósito, para que `import analise`
não puxe matplotlib e pandas quando só se quer o carregador.
"""

__all__ = ["carregar", "estatistica", "graficos", "tabelas", "estilo"]
