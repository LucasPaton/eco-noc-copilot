# Switch de agregação sem resposta

Switch que liga um POP ao roteador de borda. Quando ele cai, todas as OLTs e clientes do POP caem junto.

## Sintomas

- Alerta de indisponibilidade (ICMP) no switch, seguido em poucos minutos por alertas das OLTs e CPEs abaixo dele.
- Uso do uplink do switch some dos gráficos (sem dados recentes).

## Primeiros passos

1. Confirme a queda pingando o switch a partir do roteador de borda e de outro POP.
2. Verifique se o POP está com energia: consulte o nobreak e o alerta de energia da concessionária.
3. Cheque a porta do uplink no roteador de borda: se estiver down, suspeite de fibra rompida ou transceptor.
4. Se houver acesso pela console ou gerência fora de banda, veja se o switch travou e reinicie só com autorização do N2.
5. Abra uma ocorrência com o impacto em clientes e acione o técnico de campo do POP.

## Escalonamento

- Mais de 15 minutos sem retorno: acione o N2 de plantão e a coordenação do NOC.
- Com fibra rompida: acione a equipe de rede externa com o trecho provável.
