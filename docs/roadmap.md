# Roadmap

> **Situação (dez/2026):** a versão 0.1 do Eco entregou o núcleo das fases 1, 3 e 5 (ferramentas, agente com modo demonstração, avaliação no CI) sobre SQLite, sem Docker. Ficaram para depois: PostgreSQL + pgvector, streaming e o front em Next.js com mapa da topologia.

Cada fase é uma milestone no GitHub e termina com algo que dá para mostrar. O detalhe de cada entrega está nas issues da milestone; o porquê está em [escopo.md](escopo.md).

```mermaid
flowchart LR
    F0[Fase 0<br/>Fundação] --> F1[Fase 1<br/>API e ferramentas]
    F1 --> F2[Fase 2<br/>Base de conhecimento]
    F2 --> F3[Fase 3<br/>Agente e chat]
    F1 --> F4[Fase 4<br/>Front-end]
    F3 --> F4
    F4 --> F5[Fase 5<br/>Avaliação e entrega]
```

## Fase 0 — Fundação

Objetivo: repositório que sobe e testa vazio, com o banco base já carregado.

- Estrutura de pastas `api/`, `web/`, `db/`, `knowledge/`, `evals/`.
- Docker Compose com PostgreSQL 16 + pgvector, API e front.
- Migrações do postgres-provedor-rede copiadas para o schema `rede` e seed determinístico.
- Schema `copiloto` e papéis `copiloto_leitura` / `copiloto_app`.
- CI com lint e testes vazios passando.

Marco: `docker compose up` sobe tudo e `GET /health` responde com o banco conectado.

## Fase 1 — API e ferramentas

Objetivo: todas as consultas de rede disponíveis como ferramentas tipadas e como endpoints do painel.

- Ferramentas de leitura: `buscar_equipamento`, `impacto_queda`, `listar_ocorrencias`, `top_enlaces`, `consumo_p95`, `anomalias_latencia`.
- Proposta + confirmação para `abrir_ocorrencia`.
- Endpoints REST do painel (topologia, ocorrências, indicadores).
- Testes de cada ferramenta contra o seed.

Marco: cada ferramenta tem teste com valor esperado vindo do seed.

## Fase 2 — Base de conhecimento

Objetivo: busca que encontra o procedimento certo.

- 10 a 15 runbooks próprios e notas de RouterOS em `knowledge/`.
- Ingestão idempotente com embeddings locais.
- Busca híbrida (pgvector + tsvector + RRF) exposta como `buscar_runbook`.
- Primeiro conjunto de avaliação de recuperação (recall@5, MRR).

Marco: recall@5 medido e registrado no README.

## Fase 3 — Agente e chat

Objetivo: o chat responde com ferramenta e fonte.

- Adaptador de LLM (`mock`, local, API compatível).
- Loop de tool calling com limite de passos e registro em `chamadas_ferramenta`.
- Endpoint `POST /chat` com SSE (tokens, eventos de ferramenta, fontes, proposta de ação).
- Prompt de sistema com as regras de fonte e de recusa.

Marco: pergunta "caiu a olt-03, quem foi afetado?" respondida pelo terminal com fonte.

## Fase 4 — Front-end

Objetivo: o painel e o chat que amarram o portfólio.

- Layout, tema e componentes base.
- Mapa da topologia com impacto de queda ao clicar.
- Ocorrências e cartões de indicadores com gráficos.
- Chat com streaming, citações, painel "o que o agente fez" e confirmação de ação.

Marco: fluxo completo no navegador, coberto por um teste Playwright.

## Fase 5 — Avaliação e entrega

Objetivo: qualidade medida no CI e demo acessível.

- Avaliação de ferramentas e respostas no CI, com limites que quebram o build.
- Avaliação com LLM real por `workflow_dispatch`.
- Deploy gratuito (front, API, banco) e modo demonstração.
- README final com GIF, números da avaliação e instruções testadas.

Marco: repositório pronto para ficar público.

## Depois do MVP

Sem milestone por enquanto: autenticação e papéis, telemetria real via coletor, resumo de ocorrência para revendas, feedback de resposta, mapa geográfico. Detalhes em [escopo.md](escopo.md#depois-do-mvp).
