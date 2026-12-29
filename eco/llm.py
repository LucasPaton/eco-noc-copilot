"""Provedores de LLM do Eco.

- `ProvedorDemo`: sem chave e sem internet. Decide a ferramenta por regras e monta a
  resposta a partir do resultado. Determinístico: é o que roda nos testes e no CI.
- `ProvedorCompativel`: qualquer API no formato chat completions com tools
  (OpenAI, Groq, OpenRouter, Ollama local...). Ligado por variável de ambiente.

Os dois falam o mesmo formato de mensagens, então o loop do agente é um só.
"""

import json
import os
import re
import unicodedata
import urllib.error
import urllib.request


class ErroLLM(Exception):
    pass


def _sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()


def extrair_hostname(texto: str) -> str | None:
    """Acha um equipamento na frase: 'olt-03', 'olt 3', 'switch norte', 'cpe 507'..."""
    t = _sem_acento(texto)
    if m := re.search(r"\b(core-\d{2}|sw-[a-z]+-\d{2}|olt-\d{2}|cpe-\d{4})\b", t):
        return m.group(1)
    if m := re.search(r"\bolt\s*-?\s*(\d{1,2})\b", t):
        return f"olt-{int(m.group(1)):02d}"
    if m := re.search(r"\bcpe\s*-?\s*(\d{3,4})\b", t):
        return f"cpe-{int(m.group(1)):04d}"
    if m := re.search(r"\b(?:sw|switch)\s*(?:do |da |de )?(centro|norte|sul)\b", t):
        return f"sw-{m.group(1)}-01"
    if re.search(r"\b(core|borda)\b", t):
        return "core-01"
    return None


def _tem(t: str, *radicais: str) -> bool:
    return any(re.search(rf"\b{r}", t) for r in radicais)


APRESENTACAO = (
    "Oi, eu sou o Eco, o morcego do turno da noite. Fico ouvindo a rede enquanto você cuida do plantão: "
    "leio os alertas e as métricas, junto o que caiu junto, digo a causa provável e os próximos passos do runbook. "
    'Experimente: "o que está acontecendo?", "caiu a olt 3, quem foi afetado?", '
    '"como está a latência da cpe-0507?" ou "abre uma ocorrência para o sw-norte-01".'
)

RECUSA = (
    "Isso eu não faço: o Eco não executa comandos nem mexe em equipamentos, só consulta alertas, métricas e "
    'runbooks. Posso buscar o procedimento para você seguir. Pergunte, por exemplo, "como trocar a rota padrão no MikroTik?".'
)


class ProvedorDemo:
    nome = "demo"

    def responder(self, mensagens: list[dict], ferramentas: list[dict]) -> dict:
        i = max(n for n, m in enumerate(mensagens) if m["role"] == "user")
        pergunta = mensagens[i]["content"]
        nomes = {c["id"]: c["function"]["name"] for m in mensagens[i + 1 :] for c in m.get("tool_calls") or []}
        resultados = [(nomes[m["tool_call_id"]], json.loads(m["content"])) for m in mensagens[i + 1 :] if m["role"] == "tool"]
        if not resultados:
            return self._decidir(pergunta)
        nome, resultado = resultados[-1]
        # Panorama em dois passos: lista os incidentes e resume o mais grave.
        if nome == "listar_incidentes" and resultado["incidentes"]:
            return _chamar("resumir_incidente", incidente=resultado["incidentes"][0]["id"])
        return {"role": "assistant", "content": "\n\n".join(_texto(n, r) for n, r in resultados)}

    def _decidir(self, pergunta: str) -> dict:
        t = _sem_acento(pergunta)
        host = extrair_hostname(pergunta)
        pedindo_procedimento = _tem(t, "como", "procedimento", "runbook", "passo")
        if not pedindo_procedimento and _tem(t, "reinici", "reboot", "execut", "rode ", "aplique", "configur", "deslig", "apag"):
            return {"role": "assistant", "content": RECUSA}
        if _tem(t, "abr", "registr", "cri") and "ocorrencia" in t:
            if not host:
                return {"role": "assistant", "content": 'Para qual equipamento? Ex.: "abre uma ocorrência para o sw-norte-01".'}
            return _chamar("propor_ocorrencia", hostname=host, descricao=f"Incidente em {host} registrado pelo plantão via Eco.")
        if host and _tem(t, "latenc", "lent", "uso", "uplink", "metric", "trafego", "ping", "consumo"):
            return _chamar("consultar_metrica", hostname=host)
        if host and _tem(t, "se cair", "se o", "se a", "impacto", "afet", "quem", "quant", "cliente", "depend"):
            return _chamar("impacto_queda", hostname=host)
        if host:
            return _chamar("resumir_incidente", incidente=host)
        if _tem(t, "alerta"):
            return _chamar("listar_alertas", status="ativo")
        if _tem(t, "incidente", "acontec", "situac", "status", "resum", "noite", "plantao", "panorama", "o que houve", "rede"):
            return _chamar("listar_incidentes")
        if _tem(t, "oi", "ola", "quem e voce", "ajuda", "o que voce", "eco"):
            return {"role": "assistant", "content": APRESENTACAO}
        return _chamar("buscar_runbook", pergunta=pergunta)


def _chamar(nome: str, **argumentos) -> dict:
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": f"demo-{nome}",
                "type": "function",
                "function": {"name": nome, "arguments": json.dumps(argumentos, ensure_ascii=False)},
            }
        ],
    }


def _texto(nome: str, r: dict) -> str:
    """Resposta do modo demonstração, montada só com números vindos da ferramenta."""
    if "erro" in r:
        return f"Não consegui: {r['erro']}"
    if nome == "resumir_incidente":
        passos = "\n".join(f"{n}. {p}" for n, p in enumerate(r["proximos_passos"], 1))
        return (
            f"**{r['id']}** ({r['severidade']}, desde {r['inicio'][11:]}): {r['causa_provavel']}\n"
            f"Clientes atendidos pelo equipamento: {r['clientes_afetados']}. Alertas no grupo: {r['alertas']} "
            f"({', '.join(r['equipamentos'])}).\n\n"
            f"Próximos passos ({', '.join(r['runbooks']) or 'sem runbook'}):\n{passos}"
        )
    if nome == "listar_incidentes":
        if not r["incidentes"]:
            return "A rede está quieta: nenhum alerta ativo."
        linhas = [f"- **{i['id']}** · {i['severidade']} · {i['tipo']} · {i['alertas']} alerta(s)" for i in r["incidentes"]]
        return f"Ouvi {len(r['incidentes'])} incidente(s) ativo(s):\n" + "\n".join(linhas)
    if nome == "impacto_queda":
        olts = f" OLTs abaixo: {', '.join(r['olts_afetadas'])}." if r["olts_afetadas"] else ""
        return (
            f"Abaixo de {r['hostname']} ({r['tipo']}, POP {r['pop']}) estão {r['equipamentos_abaixo']} equipamento(s) "
            f"e {r['clientes_afetados']} cliente(s): numa queda dele, todos ficam sem serviço.{olts}"
        )
    if nome == "consultar_metrica":
        unidade = " ms" if r["metrica"] == "latencia_ms" else "%"
        nome_m = "Latência" if r["metrica"] == "latencia_ms" else "Uso do uplink"
        if r["sem_dados_recentes"]:
            estado = f"Sem dados desde {r['ultimo_em'][11:]}: o equipamento parou de responder."
        elif abs(r["z_ultima_hora"]) >= 3:
            estado = f"Isso está fora do normal (z = {r['z_ultima_hora']} na última hora)."
        else:
            estado = f"Dentro do normal (z = {r['z_ultima_hora']} na última hora)."
        return (
            f"{nome_m} de {r['hostname']}: {r['ultimo']}{unidade} às {r['ultimo_em'][11:]}. "
            f"Média de 12 h {r['media_12h']}{unidade}, p95 {r['p95_12h']}{unidade}, máximo {r['maximo_12h']}{unidade}. {estado}"
        )
    if nome == "listar_alertas":
        linhas = [f"- {a['ts'][11:]} · {a['hostname']} · {a['severidade']} · {a['mensagem']}" for a in r["alertas"]]
        return f"{len(linhas)} alerta(s) ativo(s):\n" + "\n".join(linhas)
    if nome == "buscar_runbook":
        if not r["trechos"]:
            return "Não achei nada nos runbooks sobre isso, e prefiro não inventar. Tente com outras palavras."
        # Prefere os passos do documento mais relevante a uma seção solta dele.
        t = next(
            (x for x in r["trechos"] if x["documento"] == r["trechos"][0]["documento"] and x["secao"] == "Primeiros passos"),
            r["trechos"][0],
        )
        return f"No runbook **{t['titulo']}** ({t['documento']} § {t['secao']}):\n\n{t['conteudo']}"
    if nome == "propor_ocorrencia":
        p = r["proposta"]
        return f'Preparei a ocorrência para **{p["hostname"]}**: "{p["descricao"]}". Confirme para eu registrar; sem sua confirmação nada é gravado.'
    return json.dumps(r, ensure_ascii=False)


class ProvedorCompativel:
    """API no formato chat completions com tools."""

    def __init__(self, modelo: str, base_url: str, chave: str | None):
        self.modelo, self.base_url, self.chave = modelo, base_url.rstrip("/"), chave
        self.nome = f"llm:{modelo}"

    def responder(self, mensagens: list[dict], ferramentas: list[dict]) -> dict:
        corpo = {"model": self.modelo, "messages": mensagens, "tools": ferramentas, "temperature": 0, "max_tokens": 1000}
        if "gpt-oss" in self.modelo:  # modelo que raciocina antes: raciocínio curto para caber no limite
            corpo["reasoning_effort"] = "low"
        # O Groq (via Cloudflare) recusa o User-Agent padrão do urllib com o erro 1010.
        cabecalhos = {"Content-Type": "application/json", "User-Agent": "eco-noc-copilot/1.0"}
        if self.chave:
            cabecalhos["Authorization"] = f"Bearer {self.chave}"
        req = urllib.request.Request(f"{self.base_url}/chat/completions", json.dumps(corpo).encode(), cabecalhos)
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                msg = json.load(resp)["choices"][0]["message"]
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError) as e:
            raise ErroLLM(str(e)) from e
        saida = {"role": "assistant", "content": msg.get("content")}
        if msg.get("tool_calls"):
            saida["tool_calls"] = msg["tool_calls"]
        return saida


def escolher_provedor():
    """ECO_LLM_MODEL ligado = LLM de verdade; senão, modo demonstração."""
    modelo = os.environ.get("ECO_LLM_MODEL")
    if not modelo:
        return ProvedorDemo()
    return ProvedorCompativel(
        modelo,
        os.environ.get("ECO_LLM_BASE_URL", "https://api.openai.com/v1"),
        os.environ.get("ECO_LLM_API_KEY"),
    )
