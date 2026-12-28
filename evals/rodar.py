"""Avaliação do Eco: escolha de ferramenta, fatos na resposta e recall@3 da busca.

Roda com o provedor configurado (modo demonstração por padrão) num banco novo.
Sai com código 1 se alguma métrica ficar abaixo do limite em casos.json.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from eco.agente import conversar  # noqa: E402
from eco.dados import conectar  # noqa: E402
from eco.ferramentas import buscar_runbook  # noqa: E402


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    casos = json.loads((Path(__file__).parent / "casos.json").read_text(encoding="utf-8"))
    conn = conectar(Path(tempfile.mkdtemp()) / "eval.db")

    ok_ferr = ok_fatos = 0
    print("| Pergunta | Ferramentas | Fatos |\n|---|---|---|")
    for c in casos["chat"]:
        r = conversar(conn, [{"role": "user", "content": c["pergunta"]}])
        usadas = [f["ferramenta"] for f in r["ferramentas"]]
        faltando = [f for f in c["fatos"] if f.lower() not in r["resposta"].lower()]
        ok_ferr += usadas == c["ferramentas"]
        ok_fatos += not faltando
        col_ferr = "ok" if usadas == c["ferramentas"] else f"esperado {c['ferramentas']}, veio {usadas}"
        col_fatos = "ok" if not faltando else f"faltou {faltando}"
        print(f"| {c['pergunta']} | {col_ferr} | {col_fatos} |")

    acertos, rr = 0, 0.0
    for c in casos["busca"]:
        docs = [t["documento"] for t in buscar_runbook(conn, c["pergunta"], k=3)["trechos"]]
        acertos += c["documento"] in docs
        rr += 1 / (docs.index(c["documento"]) + 1) if c["documento"] in docs else 0

    metricas = {
        "acerto_ferramenta": ok_ferr / len(casos["chat"]),
        "acerto_fatos": ok_fatos / len(casos["chat"]),
        "recall_3": acertos / len(casos["busca"]),
    }
    print(f"\nMRR da busca: {rr / len(casos['busca']):.2f}")
    falhou = False
    for nome, valor in metricas.items():
        limite = casos["limites"][nome]
        falhou |= valor < limite
        print(f"{nome}: {valor:.0%} (limite {limite:.0%}) {'ok' if valor >= limite else 'ABAIXO'}")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
