"""Banco SQLite do Eco: topologia, alertas, métricas e runbooks de uma rede fictícia.

Tudo aqui é inventado e determinístico (semente fixa): a mesma pergunta sempre
encontra os mesmos números, o que permite testar as respostas.
"""

import os
import random
import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTA_RUNBOOKS = RAIZ / "knowledge"
CAMINHO_PADRAO = RAIZ / "data" / "eco.db"

# Hora "atual" do cenário de demonstração: madrugada de plantão.
AGORA = datetime(2026, 12, 27, 3, 0)

SCHEMA = """
CREATE TABLE equipamentos (
    id        INTEGER PRIMARY KEY,
    hostname  TEXT NOT NULL UNIQUE,
    tipo      TEXT NOT NULL CHECK (tipo IN ('roteador','switch','olt','cpe')),
    pop       TEXT NOT NULL,
    ip        TEXT NOT NULL,
    pai_id    INTEGER REFERENCES equipamentos(id)
);
CREATE TABLE alertas (
    id          INTEGER PRIMARY KEY,
    ts          TEXT NOT NULL,
    hostname    TEXT NOT NULL REFERENCES equipamentos(hostname),
    severidade  TEXT NOT NULL CHECK (severidade IN ('atencao','media','alta','desastre')),
    tipo        TEXT NOT NULL CHECK (tipo IN ('indisponivel','saturacao','latencia','cpu')),
    mensagem    TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'ativo' CHECK (status IN ('ativo','resolvido'))
);
CREATE INDEX alertas_ativos ON alertas (status, hostname);
CREATE TABLE metricas (
    hostname  TEXT NOT NULL,
    metrica   TEXT NOT NULL CHECK (metrica IN ('latencia_ms','uso_uplink_pct')),
    ts        TEXT NOT NULL,
    valor     REAL NOT NULL,
    PRIMARY KEY (hostname, metrica, ts)
) WITHOUT ROWID;
CREATE TABLE ocorrencias (
    id         INTEGER PRIMARY KEY,
    criada_em  TEXT NOT NULL,
    hostname   TEXT NOT NULL REFERENCES equipamentos(hostname),
    descricao  TEXT NOT NULL
);
CREATE TABLE chamadas_ferramenta (
    id          INTEGER PRIMARY KEY,
    ts          TEXT NOT NULL DEFAULT (datetime('now')),
    ferramenta  TEXT NOT NULL,
    argumentos  TEXT NOT NULL,
    status      TEXT NOT NULL,
    duracao_ms  INTEGER NOT NULL
);
CREATE VIRTUAL TABLE trechos USING fts5(
    documento, titulo, secao, conteudo,
    tokenize = 'unicode61 remove_diacritics 2'
);
"""

# Rede fictícia: borda -> switch de agregação por POP -> OLTs -> CPEs (1 cliente cada).
OLTS = {"sw-centro-01": ["olt-01", "olt-02"], "sw-norte-01": ["olt-03", "olt-04"], "sw-sul-01": ["olt-05"]}
CPES_POR_OLT = {"olt-01": 12, "olt-02": 10, "olt-03": 14, "olt-04": 9, "olt-05": 11}

ALERTAS = [
    # (minutos antes de AGORA, hostname, severidade, tipo, mensagem, status)
    (290, "olt-02", "media", "cpu", "CPU acima de 85% por 10 minutos", "resolvido"),
    (70, "sw-centro-01", "media", "saturacao", "Uso do uplink acima de 90% (93%)", "ativo"),
    (45, "cpe-0507", "atencao", "latencia", "Latência acima do normal (142 ms)", "ativo"),
    (19, "sw-norte-01", "desastre", "indisponivel", "Sem resposta ao ICMP", "ativo"),
    (18, "olt-03", "alta", "indisponivel", "Sem resposta ao ICMP", "ativo"),
    (18, "olt-04", "alta", "indisponivel", "Sem resposta ao ICMP", "ativo"),
    (17, "cpe-0302", "media", "indisponivel", "CPE offline", "ativo"),
    (17, "cpe-0307", "media", "indisponivel", "CPE offline", "ativo"),
    (16, "cpe-0408", "media", "indisponivel", "CPE offline", "ativo"),
]


def ts(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M")


def conectar(caminho: str | os.PathLike | None = None) -> sqlite3.Connection:
    """Abre o banco; cria e popula na primeira vez. Apague o arquivo para recomeçar."""
    caminho = Path(caminho or os.environ.get("ECO_DB", CAMINHO_PADRAO))
    novo = not caminho.exists()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(caminho, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if novo:
        popular(conn)
    return conn


def popular(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    rnd = random.Random(7)

    def inserir(hostname, tipo, pop, ip, pai=None):
        pai_id = conn.execute("SELECT id FROM equipamentos WHERE hostname=?", (pai,)).fetchone()
        conn.execute(
            "INSERT INTO equipamentos (hostname, tipo, pop, ip, pai_id) VALUES (?,?,?,?,?)",
            (hostname, tipo, pop, ip, pai_id[0] if pai_id else None),
        )

    inserir("core-01", "roteador", "borda", "10.0.0.1")
    for s, (sw, olts) in enumerate(OLTS.items(), start=1):
        pop = sw.split("-")[1]
        inserir(sw, "switch", pop, f"10.{s}.0.1", "core-01")
        for olt in olts:
            n = int(olt[-2:])
            inserir(olt, "olt", pop, f"10.{s}.{n}.1", sw)
            for c in range(1, CPES_POR_OLT[olt] + 1):
                inserir(f"cpe-{n:02d}{c:02d}", "cpe", pop, f"100.64.{n}.{c}", olt)

    conn.executemany(
        "INSERT INTO alertas (ts, hostname, severidade, tipo, mensagem, status) VALUES (?,?,?,?,?,?)",
        [(ts(AGORA - timedelta(minutes=m)), *resto) for m, *resto in ALERTAS],
    )

    # Métricas a cada 10 minutos nas últimas 12 horas.
    pontos = [AGORA - timedelta(minutes=10 * i) for i in range(72, 0, -1)]
    queda = AGORA - timedelta(minutes=19)
    caidos = {"olt-03", "olt-04"}
    linhas = []
    for sw in OLTS:
        base = {"sw-centro-01": 55, "sw-norte-01": 48, "sw-sul-01": 41}[sw]
        for t in pontos:
            valor = base + rnd.uniform(-6, 6)
            if sw == "sw-centro-01" and t >= AGORA - timedelta(minutes=80):
                valor = 91 + rnd.uniform(0, 4)  # saturação no fim da noite
            if sw == "sw-norte-01" and t >= queda:
                continue  # parou de responder
            linhas.append((sw, "uso_uplink_pct", ts(t), round(valor, 1)))
    for olt, total in CPES_POR_OLT.items():
        for c in range(1, total + 1):
            cpe = f"cpe-{olt[-2:]}{c:02d}"
            base = rnd.uniform(8, 16)
            for t in pontos:
                if olt in caidos and t >= queda:
                    continue
                valor = base + rnd.gauss(0, 1.5)
                if cpe == "cpe-0507" and t >= AGORA - timedelta(minutes=50):
                    valor = 130 + rnd.uniform(0, 20)  # pico de latência isolado
                linhas.append((cpe, "latencia_ms", ts(t), round(max(valor, 1), 1)))
    conn.executemany("INSERT INTO metricas VALUES (?,?,?,?)", linhas)

    carregar_runbooks(conn)
    conn.commit()


def carregar_runbooks(conn: sqlite3.Connection) -> None:
    """Quebra cada Markdown de knowledge/ por seção (##) e indexa no FTS5."""
    for arquivo in sorted(PASTA_RUNBOOKS.glob("*.md")):
        texto = arquivo.read_text(encoding="utf-8")
        titulo = texto.splitlines()[0].lstrip("# ").strip()
        for bloco in re.split(r"^## ", texto, flags=re.M)[1:]:
            secao, _, conteudo = bloco.partition("\n")
            conn.execute(
                "INSERT INTO trechos VALUES (?,?,?,?)",
                (arquivo.name, titulo, secao.strip(), conteudo.strip()),
            )
