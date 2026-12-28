import json
from pathlib import Path

from fastapi.testclient import TestClient

from eco.app import app

cliente = TestClient(app)


def test_health_e_pagina():
    assert cliente.get("/health").json()["status"] == "ok"
    assert "Eco" in cliente.get("/").text


def test_incidentes_do_painel():
    lista = cliente.get("/incidentes").json()
    assert lista[0]["id"] == "INC-sw-norte-01" and lista[0]["proximos_passos"]


def test_chat_e_confirmacao_de_ocorrencia():
    r = cliente.post("/chat", json={"mensagens": [{"role": "user", "content": "abre uma ocorrência para o sw-norte-01"}]}).json()
    assert r["proposta"]
    assert cliente.post("/ocorrencias", json=r["proposta"]).status_code == 201


def test_chat_valida_entrada():
    assert cliente.post("/chat", json={"mensagens": []}).status_code == 422
    assert cliente.post("/chat", json={"mensagens": [{"role": "assistant", "content": "x"}]}).status_code == 422
    assert cliente.post("/ocorrencias", json={"hostname": "olt-99", "descricao": "teste"}).status_code == 404


def test_webhook_de_alerta():
    r = cliente.post(
        "/alertas", json={"hostname": "cpe-0510", "severidade": "atencao", "tipo": "latencia", "mensagem": "Latência alta"}
    )
    assert r.status_code == 201 and r.json()["id"] == "INC-cpe-0510"
    assert cliente.post("/alertas", json={"hostname": "x", "severidade": "?", "tipo": "cpu", "mensagem": "x"}).status_code == 422


def test_fluxo_n8n_e_json_valido():
    fluxo = json.loads((Path(__file__).parent.parent / "n8n" / "eco-alertas.json").read_text(encoding="utf-8"))
    assert {n["name"] for n in fluxo["nodes"]} >= {"Alerta do Zabbix", "Perguntar ao Eco"}
