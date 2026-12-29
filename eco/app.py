"""API do Eco: painel de incidentes, chat, webhook de alertas e confirmação de ocorrência."""

from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from eco import ferramentas
from eco.agente import conversar
from eco.dados import conectar
from eco.limite import do_ambiente
from eco.llm import ProvedorDemo, escolher_provedor

app = FastAPI(title="Eco · copiloto do NOC", version="0.1.0")
conn = conectar()  # ponytail: uma conexão SQLite para o processo; pool se virar multiusuário
limite = do_ambiente()
MAX_PERGUNTA = 500  # demo pública: perguntas curtas


class Mensagem(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class Chat(BaseModel):
    mensagens: list[Mensagem] = Field(min_length=1, max_length=40)


class Alerta(BaseModel):
    hostname: str = Field(max_length=40)
    severidade: Literal["atencao", "media", "alta", "desastre"]
    tipo: Literal["indisponivel", "saturacao", "latencia", "cpu"]
    mensagem: str = Field(max_length=300)


class Ocorrencia(BaseModel):
    hostname: str = Field(max_length=40)
    descricao: str = Field(min_length=3, max_length=500)


def _ou_404(funcao, *args):
    try:
        return funcao(conn, *args)
    except ferramentas.ErroFerramenta as e:
        raise HTTPException(404, str(e)) from e


@app.get("/", include_in_schema=False)
def pagina():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/health")
def health():
    return {"status": "ok", "eco": "ouvindo a rede"}


@app.get("/incidentes")
def incidentes():
    return [_ou_404(ferramentas.resumir_incidente, i["raiz"]) for i in ferramentas.listar_incidentes(conn)["incidentes"]]


@app.get("/alertas")
def alertas(status: Literal["ativo", "resolvido", "todos"] = "ativo"):
    return ferramentas.listar_alertas(conn, status)["alertas"]


@app.post("/alertas", status_code=201)
def receber_alerta(alerta: Alerta):
    """Webhook para Zabbix/n8n: grava o alerta e devolve o incidente já correlacionado."""
    return _ou_404(ferramentas.receber_alerta, alerta.hostname, alerta.severidade, alerta.tipo, alerta.mensagem)


def _visitante(request: Request) -> str:
    # Atrás do proxy do Hugging Face o IP real vem no X-Forwarded-For.
    encaminhado = request.headers.get("x-forwarded-for", "")
    return encaminhado.split(",")[0].strip() or (request.client.host if request.client else "?")


@app.post("/chat")
def chat(corpo: Chat, request: Request):
    if corpo.mensagens[-1].role != "user":
        raise HTTPException(422, "A última mensagem precisa ser do operador.")
    if len(corpo.mensagens[-1].content) > MAX_PERGUNTA:
        raise HTTPException(422, f"Pergunta longa demais para a demonstração (máximo {MAX_PERGUNTA} caracteres).")
    provedor, estourou = escolher_provedor(), None
    if provedor.nome != "demo" and (estourou := limite.registrar(_visitante(request))):
        provedor = ProvedorDemo()  # passou do limite: segue no modo demonstração, sem gastar a cota
    return conversar(conn, [m.model_dump() for m in corpo.mensagens], provedor) | {"limite": estourou}


@app.post("/ocorrencias", status_code=201)
def confirmar_ocorrencia(oc: Ocorrencia):
    """Só aqui algo é gravado: o operador confirmou a proposta do Eco."""
    return {"id": _ou_404(ferramentas.registrar_ocorrencia, oc.hostname, oc.descricao)}
