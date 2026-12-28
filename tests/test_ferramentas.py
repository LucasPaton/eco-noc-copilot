import pytest

from eco import ferramentas as f


def test_correlaciona_queda_pela_topologia(conn):
    incidentes = f.listar_incidentes(conn)["incidentes"]
    assert [i["id"] for i in incidentes] == ["INC-sw-norte-01", "INC-sw-centro-01", "INC-cpe-0507"]
    norte = incidentes[0]
    assert norte["alertas"] == 6 and norte["severidade"] == "desastre"
    assert {"olt-03", "olt-04", "cpe-0302"} <= set(norte["equipamentos"])


def test_impacto_queda_conta_clientes_abaixo(conn):
    assert f.impacto_queda(conn, "olt-03")["clientes_afetados"] == 14
    norte = f.impacto_queda(conn, "sw-norte-01")
    assert norte["clientes_afetados"] == 23 and norte["olts_afetadas"] == ["olt-03", "olt-04"]
    assert f.impacto_queda(conn, "core-01")["clientes_afetados"] == 56


def test_resumo_traz_causa_e_passos_do_runbook(conn):
    r = f.resumir_incidente(conn, "olt-04")  # qualquer equipamento do incidente serve
    assert r["raiz"] == "sw-norte-01" and r["clientes_afetados"] == 23
    assert "falha no próprio sw-norte-01" in r["causa_provavel"]
    assert r["runbooks"] == ["queda-switch-agregacao.md § Primeiros passos"]
    assert len(r["proximos_passos"]) == 5


def test_metrica_marca_anomalia_e_equipamento_mudo(conn):
    assert f.consultar_metrica(conn, "cpe-0507")["z_ultima_hora"] >= 3
    assert f.consultar_metrica(conn, "cpe-0302")["sem_dados_recentes"] is True
    normal = f.consultar_metrica(conn, "cpe-0101")
    assert abs(normal["z_ultima_hora"]) < 3 and not normal["sem_dados_recentes"]


def test_busca_ignora_acento(conn):
    docs = [t["documento"] for t in f.buscar_runbook(conn, "latencia alta")["trechos"]]
    assert docs[0] == "latencia-cliente.md"
    assert f.buscar_runbook(conn, "receita de bolo")["trechos"] == []


def test_equipamento_inexistente_vira_erro_e_fica_registrado(conn):
    assert "não existe" in f.executar(conn, "impacto_queda", {"hostname": "olt-99"})["erro"]
    assert "não existe" in f.executar(conn, "apagar_tudo", {})["erro"]
    status = [r[0] for r in conn.execute("SELECT status FROM chamadas_ferramenta")]
    assert status == ["erro", "erro"]


def test_proposta_nao_grava_e_registro_grava(conn):
    f.propor_ocorrencia(conn, "sw-norte-01", "queda")
    assert conn.execute("SELECT count(*) FROM ocorrencias").fetchone()[0] == 0
    assert f.registrar_ocorrencia(conn, "sw-norte-01", "queda") == 1


def test_alerta_novo_entra_no_incidente_certo(conn):
    r = f.receber_alerta(conn, "cpe-0301", "media", "indisponivel", "CPE offline")
    assert r["id"] == "INC-sw-norte-01" and r["alertas"] == 7
    with pytest.raises(f.ErroFerramenta):
        f.receber_alerta(conn, "cpe-0301", "gravissima", "indisponivel", "x")
