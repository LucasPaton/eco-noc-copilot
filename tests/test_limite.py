from fastapi.testclient import TestClient

from eco import app as app_mod
from eco.limite import Limite

cliente = TestClient(app_mod.app)
PERGUNTA = {"mensagens": [{"role": "user", "content": "o que está acontecendo?"}]}


def test_limite_por_visitante_e_teto_geral():
    lim = Limite(cota_diaria=100, pct_visitante=5, pct_teto=10)
    assert [lim.registrar("a") for _ in range(6)] == [None] * 5 + ["visitante"]
    assert [lim.registrar(str(i)) for i in range(6)] == [None] * 5 + ["geral"]


def test_modo_demonstracao_nao_gasta_limite(monkeypatch):
    monkeypatch.delenv("ECO_LLM_MODEL", raising=False)
    monkeypatch.setattr(app_mod, "limite", Limite(1, 1, 1))
    for _ in range(3):
        assert cliente.post("/chat", json=PERGUNTA).json()["limite"] is None


def test_estourou_o_limite_cai_no_modo_demonstracao(monkeypatch):
    monkeypatch.setenv("ECO_LLM_MODEL", "modelo-falso")
    lim = Limite(cota_diaria=10, pct_visitante=10, pct_teto=100)  # 1 por visitante, teto 10
    lim.registrar("testclient")  # gasta a única pergunta permitida
    monkeypatch.setattr(app_mod, "limite", lim)
    r = cliente.post("/chat", json=PERGUNTA).json()
    assert r["limite"] == "visitante" and r["provedor"] == "demo" and r["resposta"]


def test_pergunta_longa_demais():
    longa = {"mensagens": [{"role": "user", "content": "x" * 501}]}
    assert cliente.post("/chat", json=longa).status_code == 422
