"""Leitura dos dados brutos de uma rodada e conversão para tabelas tidy.

Uma rodada é o diretório ``data/raw/<run_id>/`` produzido pelo driver. Dentro
dele há um subdiretório por configuração e, em cada um, um por repetição.

O princípio aqui é não perder proveniência: cada linha das tabelas resultantes
carrega o identificador da execução, os níveis dos fatores e o número da
repetição. Assim qualquer número do artigo pode ser rastreado até a execução
exata que o produziu.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

ARQUIVO_ULTIMA = ".ultima-rodada"


def ler_csv_com_cabecalho(caminho: Path) -> tuple[pd.DataFrame, dict[str, str]]:
    """Lê um CSV cujas primeiras linhas são metadados iniciados por ``#``.

    Os programas de coleta gravam parâmetros no topo do próprio arquivo de
    dados, de forma que um CSV solto continue sendo interpretável. Aqui esses
    metadados voltam como dicionário.
    """
    meta: dict[str, str] = {}
    with caminho.open(encoding="utf-8") as f:
        posicao = 0
        for linha in f:
            if not linha.startswith("#"):
                break
            posicao += len(linha.encode("utf-8"))
            corpo = linha[1:].strip()
            if "=" in corpo:
                chave, _, valor = corpo.partition("=")
                meta[chave.strip()] = valor.strip()
        f.seek(0)
        df = pd.read_csv(f, comment="#")
    return df, meta


@dataclass
class Execucao:
    """Uma repetição de uma configuração."""

    diretorio: Path
    config_id: str
    repeticao: int
    fatores: dict
    metadados: dict = field(default_factory=dict)


@dataclass
class Rodada:
    """Uma rodada inteira, com todas as tabelas já concatenadas."""

    diretorio: Path
    run_id: str
    quadros: pd.DataFrame
    sistema: pd.DataFrame
    processo: pd.DataFrame
    cgroup: pd.DataFrame
    entrega: pd.DataFrame
    resumo: pd.DataFrame
    desenho: dict
    manifesto_inicial: dict
    manifesto_final: dict

    @property
    def mitigacoes(self) -> list[str]:
        if self.quadros.empty:
            return []
        return list(self.quadros["mitigacao"].dropna().unique())

    @property
    def niveis_contencao(self) -> list[int]:
        if self.quadros.empty:
            return []
        return sorted(self.quadros["contencao"].dropna().unique().tolist())

    def descrever_ambiente(self) -> str:
        """Uma linha com o essencial do ambiente, para o rodapé das figuras."""
        m = self.manifesto_inicial
        if not m:
            return ""
        cpu = m.get("cpu", {})
        sis = m.get("sistema", {})
        return (
            f"{cpu.get('modelo', '?')} | kernel {sis.get('kernel', '?')} | "
            f"governor {cpu.get('governor', '?')} | turbo "
            f"{'off' if str(cpu.get('intel_pstate_no_turbo')) == '1' else 'on'}"
        )


def _ler_json(caminho: Path) -> dict:
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def listar_execucoes(dir_rodada: Path) -> list[Execucao]:
    """Descobre as execuções pela presença de ``execucao.json``."""
    execucoes = []
    for meta in sorted(dir_rodada.glob("*/rep*/execucao.json")):
        dados = _ler_json(meta)
        if not dados:
            continue
        execucoes.append(
            Execucao(
                diretorio=meta.parent,
                config_id=dados.get("config_id", meta.parent.parent.name),
                repeticao=int(dados.get("repeticao", 0)),
                fatores=dados.get("fatores", {}),
                metadados=dados,
            )
        )
    return execucoes


def _anotar(df: pd.DataFrame, exec_: Execucao) -> pd.DataFrame:
    """Cola a proveniência em cada linha."""
    if df.empty:
        return df
    df = df.copy()
    df["config_id"] = exec_.config_id
    df["repeticao"] = exec_.repeticao
    for fator, valor in exec_.fatores.items():
        df[fator] = valor
    return df


def _concatenar(partes: list[pd.DataFrame]) -> pd.DataFrame:
    partes = [p for p in partes if p is not None and not p.empty]
    return pd.concat(partes, ignore_index=True) if partes else pd.DataFrame()


def carregar_rodada(dir_rodada: str | Path, descartar_aquecimento: bool = True) -> Rodada:
    """Carrega uma rodada inteira em memória.

    Por padrão os quadros do período de aquecimento são descartados. Eles
    existem para que o processo alcance regime permanente (cache aquecido,
    frequência estabilizada) e incluí-los na estatística misturaria transiente
    com regime.
    """
    dir_rodada = Path(dir_rodada)
    if not dir_rodada.is_dir():
        raise FileNotFoundError(f"rodada não encontrada: {dir_rodada}")

    quadros, sistema, processo, cgroup, entrega = [], [], [], [], []

    for exec_ in listar_execucoes(dir_rodada):
        arq = exec_.diretorio / "quadros.csv"
        if arq.exists():
            df, meta = ler_csv_com_cabecalho(arq)
            if descartar_aquecimento and "aquecimento" in df.columns:
                df = df[df["aquecimento"] == 0]
            df = _anotar(df, exec_)
            for chave in ("fps_alvo", "periodo_us", "trabalho_ms_alvo"):
                if chave in meta:
                    df[chave] = float(meta[chave])
            if "periodo_us" in df.columns and "folga_us" in df.columns:
                # Da liberacao nominal ate o fim do trabalho. Esta e a
                # variavel de resposta primaria do desenho experimental.
                df["latencia_us"] = df["periodo_us"] - df["folga_us"]
            if "descartados" not in df.columns:
                # Compatibilidade com pilotos anteriores ao desenho v2.
                df["descartados"] = 0
            quadros.append(df)

        for nome, destino in (("sistema.csv", sistema), ("processo.csv", processo),
                              ("cgroup.csv", cgroup), ("entrega.csv", entrega)):
            arq = exec_.diretorio / nome
            if arq.exists():
                df, _ = ler_csv_com_cabecalho(arq)
                destino.append(_anotar(df, exec_))

    resumo = pd.DataFrame()
    arq_resumo = dir_rodada / "resumo.csv"
    if arq_resumo.exists():
        resumo = pd.read_csv(arq_resumo)

    return Rodada(
        diretorio=dir_rodada,
        run_id=dir_rodada.name,
        quadros=_concatenar(quadros),
        sistema=_concatenar(sistema),
        processo=_concatenar(processo),
        cgroup=_concatenar(cgroup),
        entrega=_concatenar(entrega),
        resumo=resumo,
        desenho=_ler_json(dir_rodada / "desenho.json"),
        manifesto_inicial=_ler_json(dir_rodada / "manifesto-inicial.json"),
        manifesto_final=_ler_json(dir_rodada / "manifesto-final.json"),
    )


def ultima_rodada(dir_raw: str | Path) -> Path:
    """Caminho da rodada mais recente que o driver concluiu."""
    dir_raw = Path(dir_raw)
    marcador = dir_raw / ARQUIVO_ULTIMA
    if marcador.exists():
        candidato = dir_raw / marcador.read_text(encoding="utf-8").strip()
        if candidato.is_dir():
            return candidato
    # Reserva: a rodada com execuções mais recente pelo nome, que começa com a data.
    candidatos = [d for d in sorted(dir_raw.glob("*")) if d.is_dir() and any(d.glob("*/rep*"))]
    if not candidatos:
        raise FileNotFoundError(f"nenhuma rodada com dados em {dir_raw}")
    return candidatos[-1]


def rotular_configuracao(contencao, mitigacao) -> str:
    """Nome curto e legível de uma configuração, para eixos e legendas."""
    from analise import estilo
    if int(contencao) == 0:
        return "baseline (sem carga)"
    return f"{estilo.rotulo(str(mitigacao))}, {int(contencao)} concorrentes"
