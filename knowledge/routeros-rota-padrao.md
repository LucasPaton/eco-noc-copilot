# Nota RouterOS: trocar a rota padrão sem derrubar o acesso

Nota própria do NOC. Referência oficial: https://help.mikrotik.com/docs/spaces/ROS/pages/328084/IP+Routing

## Primeiros passos

1. Ative o modo seguro (Safe Mode) antes de mexer: se o acesso cair, a mudança é desfeita.
2. Adicione a nova rota padrão com distância maior que a atual, para não assumir de imediato.
3. Teste a nova saída com ping e traceroute usando o endereço de origem correto.
4. Inverta as distâncias, confirme a navegação e só então remova a rota antiga.
5. Saia do modo seguro para confirmar a configuração.

## Cuidados

- Nunca remova a rota antiga antes de validar a nova.
- O Eco não executa comandos em equipamentos: os passos são feitos pelo operador.
