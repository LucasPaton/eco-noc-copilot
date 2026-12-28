"""Chat do Eco no terminal: `python -m eco` (interativo) ou `python -m eco "pergunta"`."""

import sys

from eco.agente import conversar
from eco.dados import conectar


def perguntar(conn, historico: list[dict], pergunta: str) -> None:
    historico.append({"role": "user", "content": pergunta})
    r = conversar(conn, historico)
    historico.append({"role": "assistant", "content": r["resposta"]})
    print(f"\neco> {r['resposta']}")
    for c in r["ferramentas"]:
        print(f"  · {c['ferramenta']}({c['argumentos']}) → {c['erro'] or c['fonte']}")
    if r["aviso"]:
        print(f"  ! {r['aviso']}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    conn, historico = conectar(), []
    if len(sys.argv) > 1:
        return perguntar(conn, historico, " ".join(sys.argv[1:]))
    print("Eco ouvindo a rede. Pergunte algo (Enter vazio para sair).")
    while pergunta := input("\nvocê> ").strip():
        perguntar(conn, historico, pergunta)


if __name__ == "__main__":
    main()
