# CPU alta em equipamento de rede

## Sintomas

- Alerta de CPU acima de 85% por mais de 10 minutos.
- Gerência lenta, perda de pacotes de controle (OSPF, BGP) ou queda de sessões.

## Primeiros passos

1. Veja quais processos estão consumindo CPU (no RouterOS, `/tool profile`).
2. Verifique se há tráfego destinado ao próprio equipamento, como varredura ou ataque.
3. Confira mudanças recentes de configuração (regras de firewall, filas, logs em excesso).
4. Se a CPU voltar ao normal sozinha, registre o horário para correlacionar com tráfego.

## Escalonamento

- CPU travada em 100% afetando roteamento: acione o N2 imediatamente.
