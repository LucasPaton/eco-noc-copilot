"""Ferramentas que o Eco pode chamar. O LLM nunca escreve SQL: escolhe uma ferramenta
e preenche argumentos; aqui ficam as consultas, todas somente leitura, exceto
`registrar_ocorrencia`, que só a API chama depois da confirmação do operador."""

import json
import re
import sqlite3
import statistics
import time
from datetime import datetime, timedelta

from eco.dados import AGORA, ts


class ErroFerramenta(Exception):
    """Erro que volta para o agente como resultado (ex.: equipamento inexistente)."""


ORDEM_SEVERIDADE = {"atencao": 1, "media": 2, "alta": 3, "desastre": 4}


def _equipamento(conn, hostname: str) -> sqlite3.Row:
    linha = conn.execute("SELECT * FROM equipamentos WHERE hostname = ?", (hostname.strip().lower(),)).fetchone()
    if not linha:
        raise ErroFerramenta(f"Equipamento '{hostname}' não existe no inventário.")
    return linha


def listar_alertas(conn, status: str = "ativo") -> dict:
    linhas = conn.execute(
        "SELECT id, ts, hostname, severidade, tipo, mensagem, status FROM alertas WHERE ? = 'todos' OR status = ? ORDER BY ts",
        (status, status),
    ).fetchall()
    return {"alertas": [dict(r) for r in linhas], "fonte": f"tabela alertas (status={status})"}


SQL_CORRELACAO = """
WITH RECURSIVE subida(alerta_id, hostname, pai_id, nivel) AS (
    SELECT a.id, e.hostname, e.pai_id, 0
      FROM alertas a JOIN equipamentos e ON e.hostname = a.hostname
     WHERE a.status = 'ativo'
    UNION ALL
    SELECT s.alerta_id, p.hostname, p.pai_id, s.nivel + 1
      FROM subida s JOIN equipamentos p ON p.id = s.pai_id
),
-- ancestrais (ou o próprio equipamento) que também estão indisponíveis
candidatos AS (
    SELECT s.alerta_id, s.hostname, s.nivel
      FROM subida s
     WHERE EXISTS (SELECT 1 FROM alertas b
                    WHERE b.status = 'ativo' AND b.tipo = 'indisponivel' AND b.hostname = s.hostname)
)
SELECT a.*, COALESCE(
         (SELECT c.hostname FROM candidatos c WHERE c.alerta_id = a.id ORDER BY c.nivel DESC LIMIT 1),
         a.hostname) AS raiz
  FROM alertas a
 WHERE a.status = 'ativo'
 ORDER BY a.ts
"""


def listar_incidentes(conn) -> dict:
    """Agrupa alertas ativos em incidentes: quem caiu junto com um equipamento acima
    dele na topologia entra no incidente desse equipamento (a provável causa raiz).
    ponytail: correlação só pela topologia, sem janela de tempo; somar janela se
    alertas antigos e novos do mesmo ramo começarem a se misturar."""
    grupos: dict[str, list[dict]] = {}
    for linha in conn.execute(SQL_CORRELACAO):
        grupos.setdefault(linha["raiz"], []).append(dict(linha))
    incidentes = []
    for raiz, alertas in grupos.items():
        incidentes.append(
            {
                "id": f"INC-{raiz}",
                "raiz": raiz,
                "inicio": alertas[0]["ts"],
                "severidade": max((a["severidade"] for a in alertas), key=ORDEM_SEVERIDADE.get),
                "tipo": next(a["tipo"] for a in alertas if a["hostname"] == raiz),
                "alertas": len(alertas),
                "equipamentos": sorted({a["hostname"] for a in alertas}),
            }
        )
    incidentes.sort(key=lambda i: (-ORDEM_SEVERIDADE[i["severidade"]], i["inicio"]))
    return {"incidentes": incidentes, "fonte": "alertas ativos correlacionados pela topologia"}


def impacto_queda(conn, hostname: str) -> dict:
    eq = _equipamento(conn, hostname)
    linhas = conn.execute(
        """
        WITH RECURSIVE abaixo(id, hostname, tipo, nivel) AS (
            SELECT id, hostname, tipo, 0 FROM equipamentos WHERE id = ?
            UNION ALL
            SELECT e.id, e.hostname, e.tipo, a.nivel + 1
              FROM equipamentos e JOIN abaixo a ON e.pai_id = a.id
        )
        SELECT hostname, tipo FROM abaixo WHERE nivel > 0 ORDER BY hostname
        """,
        (eq["id"],),
    ).fetchall()
    por_tipo: dict[str, list[str]] = {}
    for r in linhas:
        por_tipo.setdefault(r["tipo"], []).append(r["hostname"])
    return {
        "hostname": eq["hostname"],
        "tipo": eq["tipo"],
        "pop": eq["pop"],
        "equipamentos_abaixo": len(linhas),
        "clientes_afetados": len(por_tipo.get("cpe", [])),
        "olts_afetadas": por_tipo.get("olt", []),
        "fonte": f"topologia (CTE recursiva a partir de {eq['hostname']})",
    }


def consultar_metrica(conn, hostname: str) -> dict:
    """Latência (CPE) ou uso do uplink (switch) nas últimas 12 h, com z-score da última hora."""
    eq = _equipamento(conn, hostname)
    metrica = {"cpe": "latencia_ms", "switch": "uso_uplink_pct"}.get(eq["tipo"])
    if not metrica:
        raise ErroFerramenta(f"Não há métrica coletada para {eq['tipo']} {eq['hostname']}.")
    serie = conn.execute(
        "SELECT ts, valor FROM metricas WHERE hostname = ? AND metrica = ? ORDER BY ts",
        (eq["hostname"], metrica),
    ).fetchall()
    valores = [r["valor"] for r in serie]
    base, recente = valores[:-6], valores[-6:]
    media, desvio = statistics.fmean(base), statistics.pstdev(base) or 1.0
    ultimo_ts = serie[-1]["ts"]
    return {
        "hostname": eq["hostname"],
        "metrica": metrica,
        "ultimo": recente[-1],
        "ultimo_em": ultimo_ts,
        "media_12h": round(media, 1),
        "p95_12h": round(statistics.quantiles(valores, n=20)[-1], 1),
        "maximo_12h": max(valores),
        "z_ultima_hora": round((statistics.fmean(recente) - media) / desvio, 1),
        "sem_dados_recentes": datetime.strptime(ultimo_ts, "%Y-%m-%d %H:%M") < AGORA - timedelta(minutes=15),
        "fonte": f"metricas.{metrica} de {eq['hostname']} (12 h, coleta a cada 10 min)",
    }


PALAVRAS_VAZIAS = set("que qual quais como para com uma por dos das nos nas não está esta isso essa esse você".split())


def buscar_runbook(conn, pergunta: str, k: int = 3) -> dict:
    palavras = [p for p in re.findall(r"\w{3,}", pergunta.lower()) if p not in PALAVRAS_VAZIAS]
    if not palavras:
        return {"trechos": [], "fonte": "runbooks"}
    consulta = " OR ".join(f'"{p}"' for p in palavras)
    linhas = conn.execute(
        "SELECT documento, titulo, secao, conteudo, bm25(trechos, 0, 3, 2, 1) AS pontuacao "
        "FROM trechos WHERE trechos MATCH ? ORDER BY pontuacao LIMIT ?",
        (consulta, k),
    ).fetchall()
    return {
        "trechos": [dict(r) | {"pontuacao": round(-r["pontuacao"], 2)} for r in linhas],
        "fonte": "runbooks em knowledge/ (busca FTS5 com BM25)",
    }


CONSULTA_PASSOS = {
    "indisponivel": "equipamento sem resposta queda",
    "saturacao": "uplink saturado uso alto",
    "latencia": "latência alta cliente",
    "cpu": "cpu alta",
}


def resumir_incidente(conn, incidente: str) -> dict:
    alvo = incidente.removeprefix("INC-").strip().lower()
    incidentes = listar_incidentes(conn)["incidentes"]
    inc = next((i for i in incidentes if alvo == i["raiz"] or alvo in i["equipamentos"]), None)
    if not inc:
        raise ErroFerramenta(f"Não há incidente ativo envolvendo '{alvo}'.")
    raiz = inc["raiz"]
    eq = _equipamento(conn, raiz)
    impacto = impacto_queda(conn, raiz)
    clientes = impacto["clientes_afetados"] if eq["tipo"] != "cpe" else 1
    abaixo = inc["alertas"] - 1
    if inc["tipo"] == "indisponivel" and abaixo:
        causa = (
            f"{raiz} parou de responder e, logo depois, {abaixo} alerta(s) de equipamentos abaixo dele. "
            f"O padrão aponta para falha no próprio {raiz} (energia, travamento ou perda do uplink), "
            "não em cada equipamento."
        )
    elif inc["tipo"] == "indisponivel":
        causa = f"{raiz} está sem resposta e nada acima dele caiu: o problema é local no {eq['tipo']}."
    elif inc["tipo"] == "saturacao":
        m = consultar_metrica(conn, raiz)
        causa = (
            f"O uplink de {raiz} está em {m['ultimo']}% (média de 12 h: {m['media_12h']}%). "
            "Tráfego acima da capacidade do enlace: clientes abaixo dele podem sentir lentidão."
        )
    elif inc["tipo"] == "latencia":
        m = consultar_metrica(conn, raiz)
        causa = (
            f"Latência de {raiz} em {m['ultimo']} ms contra média de {m['media_12h']} ms "
            f"(z = {m['z_ultima_hora']}). O resto da OLT não alarmou: problema local do cliente."
        )
    else:
        causa = f"Alerta de {inc['tipo']} em {raiz}."
    consulta = f"{CONSULTA_PASSOS.get(inc['tipo'], inc['tipo'])} {eq['tipo']}"
    trechos = buscar_runbook(conn, consulta, k=6)["trechos"]
    runbook = next((t for t in trechos if t["secao"] == "Primeiros passos"), None)
    passos = []
    if runbook:
        passos = [
            re.sub(r"^\s*\d+\.\s*", "", linha) for linha in runbook["conteudo"].splitlines() if re.match(r"^\s*\d+\.\s", linha)
        ]
    return inc | {
        "clientes_afetados": clientes,
        "causa_provavel": causa,
        "proximos_passos": passos,
        "runbooks": [f"{runbook['documento']} § {runbook['secao']}"] if runbook else [],
        "fonte": f"incidente {inc['id']}, topologia e runbooks",
    }


def propor_ocorrencia(conn, hostname: str, descricao: str) -> dict:
    """Não grava nada: devolve uma proposta que o operador precisa confirmar."""
    eq = _equipamento(conn, hostname)
    return {
        "proposta": {"hostname": eq["hostname"], "descricao": descricao.strip()[:500]},
        "requer_confirmacao": True,
        "fonte": "proposta (nada foi gravado)",
    }


def registrar_ocorrencia(conn, hostname: str, descricao: str) -> int:
    eq = _equipamento(conn, hostname)
    cur = conn.execute(
        "INSERT INTO ocorrencias (criada_em, hostname, descricao) VALUES (?,?,?)",
        (ts(datetime.now()), eq["hostname"], descricao.strip()[:500]),
    )
    conn.commit()
    return cur.lastrowid


def receber_alerta(conn, hostname: str, severidade: str, tipo: str, mensagem: str) -> dict:
    """Entrada do webhook (Zabbix, n8n...): grava o alerta e devolve o incidente em que ele caiu."""
    _equipamento(conn, hostname)
    try:
        conn.execute(
            "INSERT INTO alertas (ts, hostname, severidade, tipo, mensagem) VALUES (?,?,?,?,?)",
            (ts(datetime.now()), hostname.strip().lower(), severidade, tipo, mensagem),
        )
    except sqlite3.IntegrityError as e:
        raise ErroFerramenta(f"Alerta inválido: {e}") from e
    conn.commit()
    return resumir_incidente(conn, hostname)


FERRAMENTAS = {
    "listar_incidentes": listar_incidentes,
    "resumir_incidente": resumir_incidente,
    "listar_alertas": listar_alertas,
    "impacto_queda": impacto_queda,
    "consultar_metrica": consultar_metrica,
    "buscar_runbook": buscar_runbook,
    "propor_ocorrencia": propor_ocorrencia,
}


def _params(props: dict, obrigatorios: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": obrigatorios}


HOST = {"type": "string", "description": "hostname, ex.: olt-03, sw-norte-01, cpe-0507"}

# Catálogo no formato de tools da API de chat completions.
CATALOGO = [
    {"type": "function", "function": {"name": n, "description": d, "parameters": p}}
    for n, d, p in [
        ("listar_incidentes", "Incidentes ativos: alertas agrupados pela causa raiz na topologia.", _params({}, [])),
        (
            "resumir_incidente",
            "Resumo de um incidente: causa provável, clientes afetados e próximos passos do runbook.",
            _params(
                {"incidente": {"type": "string", "description": "id (INC-sw-norte-01) ou hostname envolvido"}}, ["incidente"]
            ),
        ),
        (
            "listar_alertas",
            "Alertas brutos do monitoramento.",
            _params({"status": {"type": "string", "enum": ["ativo", "resolvido", "todos"]}}, []),
        ),
        (
            "impacto_queda",
            "Equipamentos e clientes abaixo de um equipamento na topologia.",
            _params({"hostname": HOST}, ["hostname"]),
        ),
        (
            "consultar_metrica",
            "Latência de um CPE ou uso do uplink de um switch nas últimas 12 h, com z-score.",
            _params({"hostname": HOST}, ["hostname"]),
        ),
        (
            "buscar_runbook",
            "Busca nos procedimentos (runbooks) do NOC.",
            _params({"pergunta": {"type": "string"}}, ["pergunta"]),
        ),
        (
            "propor_ocorrencia",
            "Propõe abrir uma ocorrência. Não grava: o operador confirma na interface.",
            _params({"hostname": HOST, "descricao": {"type": "string"}}, ["hostname", "descricao"]),
        ),
    ]
]


def executar(conn, nome: str, argumentos: dict) -> dict:
    """Executa uma ferramenta pelo nome, registra a chamada e devolve resultado ou erro."""
    inicio = time.perf_counter()
    try:
        if nome not in FERRAMENTAS:
            raise ErroFerramenta(f"Ferramenta '{nome}' não existe.")
        resultado, status = FERRAMENTAS[nome](conn, **argumentos), "ok"
    except (ErroFerramenta, TypeError) as e:
        resultado, status = {"erro": str(e)}, "erro"
    conn.execute(
        "INSERT INTO chamadas_ferramenta (ferramenta, argumentos, status, duracao_ms) VALUES (?,?,?,?)",
        (nome, json.dumps(argumentos, ensure_ascii=False), status, int((time.perf_counter() - inicio) * 1000)),
    )
    conn.commit()
    return resultado
