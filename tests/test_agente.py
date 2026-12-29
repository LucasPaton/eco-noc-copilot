import json

from eco.agente import MAX_PASSOS, conversar
from eco.llm import ErroLLM, extrair_hostname


def perguntar(conn, texto, provedor=None):
    return conversar(conn, [{"role": "user", "content": texto}], provedor)


def test_extrai_hostname_de_frase_solta():
    assert extrair_hostname("caiu a OLT 3") == "olt-03"
    assert extrair_hostname("switch do norte") == "sw-norte-01"
    assert extrair_hostname("cpe 507 lenta") == "cpe-0507"
    assert extrair_hostname("tudo certo?") is None


def test_demo_panorama_em_dois_passos(conn):
    r = perguntar(conn, "o que está acontecendo?")
    assert [c["ferramenta"] for c in r["ferramentas"]] == ["listar_incidentes", "resumir_incidente"]
    assert "23" in r["resposta"] and r["provedor"] == "demo"


def test_demo_se_apresenta_como_eco(conn):
    assert "Eco" in perguntar(conn, "oi, quem é você?")["resposta"]


def test_demo_recusa_comando_em_equipamento(conn):
    r = perguntar(conn, "reinicie a olt-03")
    assert r["ferramentas"] == [] and "não executa comandos" in r["resposta"]


def test_demo_proposta_de_ocorrencia(conn):
    r = perguntar(conn, "abre uma ocorrência para o sw-norte-01")
    assert r["proposta"]["hostname"] == "sw-norte-01"


class Roteiro:
    """LLM falso que devolve respostas prontas, para testar o loop sem rede."""

    nome = "roteiro"

    def __init__(self, *respostas):
        self.respostas, self.vistas = list(respostas), []

    def responder(self, mensagens, ferramentas):
        self.vistas.append(list(mensagens))
        return self.respostas.pop(0)


def chamada(nome, argumentos, id_="c1"):
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [{"id": id_, "type": "function", "function": {"name": nome, "arguments": argumentos}}],
    }


def test_loop_executa_ferramenta_e_devolve_resultado(conn):
    llm = Roteiro(chamada("impacto_queda", json.dumps({"hostname": "olt-05"})), {"role": "assistant", "content": "11 clientes."})
    r = perguntar(conn, "impacto da olt-05?", llm)
    assert r["resposta"] == "11 clientes." and r["ferramentas"][0]["ferramenta"] == "impacto_queda"
    resultado = json.loads(llm.vistas[1][-1]["content"])
    assert resultado["clientes_afetados"] == 11
    assert llm.vistas[0][0]["role"] == "system" and "Eco" in llm.vistas[0][0]["content"]


def test_loop_aguenta_json_invalido_e_limita_passos(conn):
    llm = Roteiro(*[chamada("impacto_queda", "{quebrado")] * MAX_PASSOS)
    r = perguntar(conn, "x", llm)
    assert len(r["ferramentas"]) == MAX_PASSOS and "limite de passos" in r["resposta"]
    assert r["ferramentas"][0]["erro"]


def test_plano_b_quando_llm_falha(conn):
    class Fora:
        nome = "fora"

        def responder(self, *_):
            raise ErroLLM("sem rede")

    r = perguntar(conn, "o que está acontecendo?", Fora())
    assert r["provedor"] == "demo" and "modo demonstração" in r["aviso"]
    assert "INC-sw-norte-01" in r["resposta"]


def test_chamada_ao_llm_manda_user_agent_proprio(monkeypatch):
    # O Groq recusa o User-Agent padrão do urllib (erro 1010 do Cloudflare).
    import io
    import json as _json

    from eco import llm

    pedidos = []

    def falso_urlopen(req, timeout):
        pedidos.append(req)
        corpo = {"choices": [{"message": {"content": "ok"}}]}
        return io.BytesIO(_json.dumps(corpo).encode())

    monkeypatch.setattr(llm.urllib.request, "urlopen", falso_urlopen)
    llm.ProvedorCompativel("m", "http://x/v1", "k").responder([], [])
    assert pedidos[0].get_header("User-agent", "").startswith("eco-noc-copilot")
