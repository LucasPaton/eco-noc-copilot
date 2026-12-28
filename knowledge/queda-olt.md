# OLT sem resposta

OLT é o equipamento que atende os clientes de fibra (GPON) de uma região.

## Sintomas

- Alerta de indisponibilidade na OLT e vários CPEs offline da mesma OLT.
- Se o switch acima da OLT também caiu, trate pelo runbook de switch de agregação.

## Primeiros passos

1. Veja se o switch de agregação acima da OLT responde; se não responder, siga o runbook do switch.
2. Confira a porta da OLT no switch (link, erros, negociação).
3. Verifique energia e temperatura do armário da OLT.
4. Se a OLT responder mas as PONs estiverem down, cheque a placa e o alarme de PON.
5. Registre a ocorrência com a lista de PONs e clientes afetados.

## Escalonamento

- OLT inteira fora por mais de 10 minutos: acione o N2 e o técnico de campo.
