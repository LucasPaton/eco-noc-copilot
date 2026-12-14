# NOC Copilot

Assistente de operação de rede para provedor de internet: painel da rede e chat que responde com dados do banco e procedimentos, sempre citando a fonte.

![Status](https://img.shields.io/badge/status-em%20constru%C3%A7%C3%A3o-orange)
![Python](https://img.shields.io/badge/Python-FastAPI-009688?logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-TypeScript-000000?logo=nextdotjs&logoColor=white)
![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16%20%2B%20pgvector-336791?logo=postgresql&logoColor=white)
[![Licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-green)](LICENSE)

> **Em construção.** Este repositório ainda não tem código: hoje ele contém o escopo, a arquitetura e o plano de execução. Tudo abaixo descreve o produto planejado. O andamento está nas [milestones](https://github.com/LucasPaton/noc-copilot/milestones) e [issues](https://github.com/LucasPaton/noc-copilot/issues).

**[Escopo completo](docs/escopo.md)** · **[Roadmap](docs/roadmap.md)**

```mermaid
flowchart LR
    U[Analista do NOC] --> FE[Next.js<br/>painel + chat]
    FE -- REST / SSE --> API[FastAPI]
    API --> AG[Agente com ferramentas]
    AG --> LLM{{LLM trocável<br/>mock / local / API}}
    AG -- somente leitura --> REDE[(PostgreSQL<br/>topologia, contratos, métricas)]
    AG --> KB[(pgvector<br/>runbooks e notas RouterOS)]
```

## Sobre

Trabalho na operação de rede de um provedor, e o plantão repete as mesmas perguntas: quem caiu junto com esta OLT, qual enlace está no limite, se a latência de um cliente foi mesmo anormal, qual o procedimento para uma troca no MikroTik. As respostas ficam espalhadas entre banco, runbooks e documentação. O NOC Copilot junta tudo num painel e num chat em português que consulta o banco por ferramentas tipadas, busca nos procedimentos e mostra de onde veio cada número.

Ele é construído sobre o banco do projeto [postgres-provedor-rede](https://github.com/LucasPaton/postgres-provedor-rede) (topologia em grafo, CTE recursiva de impacto de queda, p95, anomalias de latência).

## Funcionalidades (planejadas para o MVP)

- Mapa da topologia (POP > switch > OLT > CPE) com o impacto de queda de qualquer equipamento ao clicar.
- Ocorrências e indicadores: top enlaces, consumo p95, latência com anomalias marcadas.
- Chat com resposta em streaming, citação de fonte e painel mostrando cada ferramenta chamada.
- Busca híbrida (vetorial + texto completo) em runbooks e notas de RouterOS.
- Ação de escrita (abrir ocorrência) só com confirmação explícita do analista.
- Provedor de LLM trocável por variável de ambiente; modo `mock` determinístico para testes.
- Avaliação das respostas no CI: recuperação, escolha de ferramenta e fatos esperados.

## Arquitetura

```mermaid
flowchart LR
    FE[Front-end Next.js] -- REST / SSE --> API[API FastAPI]
    API --> AG[Agente<br/>loop de tool calling]
    AG --> LLM{{Adaptador de LLM}}
    AG --> T[Ferramentas tipadas<br/>Pydantic]
    AG --> R[Busca híbrida<br/>pgvector + tsvector]
    T -- papel copiloto_leitura --> DBR[(schema rede)]
    R --> DBC[(schema copiloto)]
    ING[Ingestão de Markdown<br/>embeddings locais] --> DBC
    EV[Avaliação no CI] --> API
```

- **Front-end**: painel e chat; recebe tokens e eventos de ferramenta por Server-Sent Events.
- **Agente**: loop próprio, sem framework, com limite de passos. O LLM nunca escreve SQL: escolhe uma ferramenta e preenche argumentos validados.
- **Ferramentas**: wrappers das funções do banco base (`equipamentos_a_jusante`, `consumo_p95`, `top_enlaces`, `latencia_com_anomalias`), executadas com papel somente leitura.
- **Base de conhecimento**: runbooks próprios em Markdown, quebrados por seção, com embeddings gerados localmente.
- **Avaliação**: perguntas de referência com resposta exata tirada do seed determinístico do banco.

Detalhes, modelo de dados e assinaturas das ferramentas em [docs/escopo.md](docs/escopo.md).

## Stack

| Camada | Tecnologia |
|---|---|
| Front-end | Next.js (App Router), TypeScript, Tailwind CSS, React Flow, Recharts |
| API | FastAPI, Pydantic v2, psycopg 3 |
| Banco | PostgreSQL 16, pgvector |
| IA | Adaptador de LLM compatível com chat completions, embeddings locais (sentence-transformers) |
| Testes | pytest, Vitest, Playwright |
| Infra | Docker Compose, GitHub Actions |

## Como rodar

Ainda não há o que rodar. Quando a Fase 0 do [roadmap](docs/roadmap.md) terminar, o caminho será:

```bash
git clone https://github.com/LucasPaton/noc-copilot.git
cd noc-copilot
cp .env.example .env      # LLM_PROVIDER=mock funciona sem chave
docker compose up
```

## Estrutura do projeto (planejada)

```
api/         FastAPI: endpoints, agente, ferramentas, adaptador de LLM
web/         Next.js: painel, topologia, chat
db/          migrações do schema rede (base) e do schema copiloto
knowledge/   runbooks e notas de RouterOS em Markdown
evals/       perguntas de referência, limites e script de avaliação
docs/        escopo e roadmap
```

## Decisões técnicas

- Escolhi **ferramentas tipadas em vez de texto-para-SQL** porque num NOC um número errado vira comunicado errado para revenda; a ferramenta limita o que o LLM pode consultar e torna a resposta testável.
- Escolhi **pgvector no mesmo PostgreSQL** em vez de um banco vetorial separado porque a busca híbrida com `tsvector` sai nativa e é um serviço a menos para manter.
- Escolhi **loop de agente próprio** em vez de framework porque são poucas ferramentas e quero cada passo visível, registrado e testável.
- Escolhi **LLM trocável com modo mock** porque o CI precisa ser determinístico e gratuito, e nenhum fornecedor deve ser obrigatório.
- Escolhi **escrita só com confirmação humana** porque o agente não deve ter efeito colateral sozinho; o papel de banco usado nas consultas é somente leitura.

## Próximos passos

Seguir as fases do [roadmap](docs/roadmap.md): fundação, API e ferramentas, base de conhecimento, agente, front-end, avaliação e deploy.

## Autor

Lucas Paton — [LinkedIn](https://www.linkedin.com/in/lucas-paton-120620268) · [GitHub](https://github.com/LucasPaton)

## Licença

[MIT](LICENSE)
