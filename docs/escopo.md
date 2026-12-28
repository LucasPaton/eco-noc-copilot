# Escopo do NOC Copilot (Eco)

Documento de escopo escrito antes da implementação. O projeto ganhou nome e persona (**Eco**) e a primeira versão saiu mais enxuta que este plano: SQLite com FTS5 no lugar de PostgreSQL com pgvector, e uma página única no lugar do front em Next.js, para rodar sem Docker. O que existe de fato está no [README](../README.md); o restante continua valendo como direção.

## 1. Problema

Num provedor regional, o NOC (centro de operação de rede) responde às mesmas perguntas várias vezes por plantão:

- "Caiu a OLT-03: quantos clientes ficaram sem serviço e de quais revendas?"
- "Qual enlace está no limite hoje?"
- "A latência deste cliente ontem à noite foi anormal ou é reclamação sem base?"
- "Qual é o procedimento para trocar a rota padrão num MikroTik sem derrubar a sessão?"

As respostas estão espalhadas: parte no banco (topologia, contratos, métricas), parte em runbooks escritos por quem já resolveu o problema, parte na documentação do RouterOS. Quem está de plantão, principalmente quem é novo, perde tempo juntando essas peças, e a resposta raramente vem com a fonte.

O NOC Copilot junta as três coisas: um painel com o estado da rede e um chat que responde em português, consulta o banco por ferramentas bem definidas, busca nos procedimentos e **sempre mostra de onde tirou cada informação**.

## 2. Personas

| Persona | Quem é | O que precisa |
|---|---|---|
| Analista N1 de plantão | Atende o telefone, abre ocorrência, segue procedimento | Saber rápido o impacto de uma queda e qual runbook seguir, sem escrever SQL |
| Analista N2 de redes | Mexe em roteador, investiga gargalo e latência | Dados de p95, top enlaces e anomalias com o número exato, e o comando RouterOS certo |
| Coordenação do NOC | Acompanha indicadores e comunica revendas | Visão geral do painel e um resumo de ocorrência que possa ser repassado |
| Recrutador / avaliador técnico | Lê o repositório | Entender a arquitetura em minutos e ver que a qualidade das respostas é medida, não prometida |

## 3. Funcionalidades

### MVP

**Painel**
- Mapa da topologia (grafo POP > switch > OLT > CPE) com estado de cada equipamento; clicar num nó mostra detalhes e o impacto de uma queda dele.
- Lista de ocorrências abertas e fechadas, com equipamentos e clientes afetados.
- Cartões de indicadores: top enlaces por utilização, latência com anomalias marcadas, consumo p95.

**Chat**
- Pergunta em linguagem natural, resposta em streaming.
- Cada resposta lista as fontes: trecho de runbook (documento + seção) e/ou ferramenta chamada com os parâmetros usados.
- Painel lateral "o que o agente fez": ferramentas chamadas, argumentos, tempo e linhas retornadas.
- Ação de escrita (abrir ocorrência) só acontece depois de confirmação explícita do usuário na interface.

**Base de conhecimento (RAG)**
- Ingestão de runbooks próprios em Markdown e de notas de RouterOS escritas no projeto (com link para a documentação oficial).
- Busca híbrida: vetorial (pgvector) + texto completo do PostgreSQL, combinadas por RRF.

**Qualidade e operação**
- Provedor de LLM trocável por variável de ambiente; modo `mock` determinístico para testes e CI.
- Conjunto de avaliação (perguntas de referência) rodando no CI com limite mínimo de acerto.
- Docker Compose sobe tudo com um comando; testes de backend e front no CI.

### Depois do MVP

- Autenticação e papéis (N1 só lê; N2 pode abrir ocorrência), reaproveitando o RLS por revenda do banco base.
- Ingestão de telemetria real via coletor do `telemetria-mikrotik-demo`, em vez de dados gerados.
- Resumo automático de ocorrência para enviar a revendas.
- Feedback de resposta (útil / não útil) alimentando o conjunto de avaliação.
- Avaliação com LLM real agendada (semanal) e comparação entre provedores.
- Mapa geográfico (coordenadas dos POPs) além do grafo lógico.

### Fora do escopo

- Executar comandos em equipamentos reais. O agente **não** tem acesso a roteadores; só consulta o banco e os documentos.
- Substituir sistema de monitoramento (Zabbix, LibreNMS etc.). O projeto lê dados, não coleta.

## 4. Arquitetura

```mermaid
flowchart LR
    U[Analista no navegador] --> FE[Front-end Next.js<br/>painel + chat]
    FE -- REST / SSE --> API[API FastAPI]

    subgraph Backend
        API --> AG[Agente<br/>loop de tool calling]
        AG --> LLM{{Adaptador de LLM<br/>mock / local / API compatível}}
        AG --> TOOLS[Ferramentas tipadas]
        AG --> RAG[Busca híbrida]
    end

    TOOLS -- papel somente leitura --> DBR[(Schema rede<br/>postgres-provedor-rede)]
    TOOLS -- confirmação humana --> OC[abrir_ocorrencia]
    OC --> DBR
    RAG --> DBC[(Schema copiloto<br/>documentos + pgvector)]
    API --> DBC

    ING[Ingestão de documentos<br/>runbooks Markdown] --> EMB[Embeddings locais] --> DBC
    EVAL[Avaliação no CI] --> API
```

- **Front-end**: Next.js (App Router) em TypeScript. Painel lê endpoints REST; o chat recebe tokens e eventos de ferramenta por Server-Sent Events.
- **API**: FastAPI com Pydantic. Expõe endpoints de painel (topologia, ocorrências, indicadores) e o endpoint de chat.
- **Agente**: loop simples escrito no projeto (sem framework de agente): manda a conversa e o catálogo de ferramentas ao LLM, executa as chamadas pedidas, devolve o resultado, repete até a resposta final ou até o limite de passos.
- **Adaptador de LLM**: uma interface com três implementações: `mock` (determinística, para testes), servidor local compatível com a API de chat da OpenAI (por exemplo Ollama) e qualquer API hospedada compatível. Escolha por `LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`.
- **Banco**: um único PostgreSQL 16 com dois schemas. `rede` vem do projeto [postgres-provedor-rede](https://github.com/LucasPaton/postgres-provedor-rede) (cópia versionada das migrações, com o commit de origem anotado). `copiloto` guarda documentos, trechos, embeddings, conversas e o log de ferramentas.
- **Ingestão**: script que lê `knowledge/`, quebra por seção do Markdown, gera embeddings localmente e grava em `copiloto.trechos`. Idempotente por hash do conteúdo.

### Fluxo de uma pergunta

```mermaid
sequenceDiagram
    participant U as Analista
    participant FE as Front-end
    participant API as API
    participant AG as Agente
    participant L as LLM
    participant DB as PostgreSQL

    U->>FE: "Caiu a olt-03, quem foi afetado?"
    FE->>API: POST /chat (SSE)
    API->>AG: conversa + catálogo de ferramentas
    AG->>L: mensagens + ferramentas
    L-->>AG: chamar impacto_queda(hostname="olt-03")
    AG->>DB: equipamentos_a_jusante(...)
    DB-->>AG: equipamentos a jusante + contratos afetados
    AG->>L: resultado da ferramenta
    L-->>AG: chamar buscar_runbook("queda de OLT")
    AG->>DB: busca híbrida em copiloto.trechos
    DB-->>AG: 3 trechos com fonte
    AG->>L: resultado da ferramenta
    L-->>AG: resposta final com citações
    AG-->>FE: tokens + eventos de ferramenta + fontes
```

## 5. Modelo de dados

O schema `rede` é o do postgres-provedor-rede, sem alterações (revendas, clientes, planos, contratos, equipamentos, enlaces, metricas_interface particionada, ocorrencias, ocorrencia_contratos, auditoria). O NOC Copilot só acrescenta o schema `copiloto`:

```mermaid
erDiagram
    documentos ||--o{ trechos : "dividido em"
    conversas ||--o{ mensagens : "contém"
    mensagens ||--o{ chamadas_ferramenta : "dispara"
    mensagens ||--o{ citacoes : "cita"
    trechos ||--o{ citacoes : "citado em"

    documentos {
        bigint id PK
        text caminho UK "knowledge/runbooks/queda-olt.md"
        text titulo
        text tipo "runbook | routeros | glossario"
        text url_origem "link oficial, quando houver"
        text hash_conteudo
        timestamptz ingerido_em
    }
    trechos {
        bigint id PK
        bigint documento_id FK
        int ordem
        text secao "título da seção"
        text conteudo
        tsvector busca "gerado, portuguese"
        vector embedding "pgvector, dimensão do modelo"
    }
    conversas {
        uuid id PK
        timestamptz criada_em
    }
    mensagens {
        bigint id PK
        uuid conversa_id FK
        text papel "user | assistant | tool"
        text conteudo
        text provedor_llm
        int tokens_entrada
        int tokens_saida
        timestamptz criada_em
    }
    chamadas_ferramenta {
        bigint id PK
        bigint mensagem_id FK
        text ferramenta
        jsonb argumentos
        jsonb resultado_resumo
        int linhas
        int duracao_ms
        text status "ok | erro | aguardando_confirmacao | recusada"
    }
    citacoes {
        bigint mensagem_id FK
        bigint trecho_id FK
        real pontuacao
    }
```

Índices previstos: HNSW em `trechos.embedding` (cosseno), GIN em `trechos.busca`, `(conversa_id, criada_em)` em `mensagens`.

Papéis no banco:
- `copiloto_leitura`: `SELECT` no schema `rede` e `EXECUTE` nas funções de análise. É com ele que as ferramentas de leitura conectam.
- `copiloto_app`: leitura e escrita no schema `copiloto`; `EXECUTE` em `abrir_ocorrencia`, usado só depois da confirmação humana.

## 6. Ferramentas do agente

Todas as ferramentas têm entrada e saída validadas por Pydantic, limite de linhas (padrão 50) e tempo máximo (`statement_timeout` de 5 s). O LLM nunca escreve SQL: escolhe uma ferramenta e preenche os argumentos. Cada resultado volta com um campo `fonte` que o front transforma em citação.

```python
# Leitura de rede (papel copiloto_leitura)

def buscar_equipamento(texto: str, limite: int = 10) -> list[Equipamento]:
    """Resolve nome aproximado ("olt 3", "sw centro") para hostname, tipo, IP e id."""

def impacto_queda(hostname: str) -> ImpactoQueda:
    """Usa equipamentos_a_jusante(): equipamentos a jusante com profundidade e caminho,
    total de contratos ativos afetados e contagem por revenda."""

def listar_ocorrencias(status: Literal["aberta", "fechada", "todas"] = "aberta",
                       desde: datetime | None = None, limite: int = 20) -> list[Ocorrencia]:
    """Ocorrências com equipamento, descrição, equipamentos e clientes afetados."""

def top_enlaces(inicio: date, fim: date, n: int = 5) -> list[EnlaceDia]:
    """Usa top_enlaces(): enlaces mais carregados por dia, utilização e variação."""

def consumo_p95(inicio: datetime, fim: datetime, cliente: str | None = None,
                limite: int = 10) -> list[ConsumoCliente]:
    """Usa consumo_p95(): p95, pico e % do plano por cliente no período."""

def anomalias_latencia(hostname_cpe: str, inicio: datetime, fim: datetime,
                       z_min: float = 3.0) -> SerieLatencia:
    """Usa latencia_com_anomalias(): série com média móvel, z-score e pontos anômalos."""

# Conhecimento (schema copiloto)

def buscar_runbook(pergunta: str, tipo: Literal["runbook", "routeros", "todos"] = "todos",
                   k: int = 5) -> list[Trecho]:
    """Busca híbrida (pgvector + tsvector, RRF). Devolve documento, seção, conteúdo e pontuação."""

# Escrita (exige confirmação humana)

def abrir_ocorrencia(hostname: str, descricao: str) -> PropostaAcao:
    """Não executa. Devolve uma proposta que o front mostra com botão Confirmar.
    Só depois da confirmação a API chama a função abrir_ocorrencia() do banco."""
```

Regras do agente:
- Máximo de 6 passos de ferramenta por pergunta; ao estourar, responde com o que tem e avisa.
- Se nenhuma ferramenta nem trecho sustentar a resposta, diz que não sabe em vez de inventar.
- Números (clientes afetados, p95, utilização) só podem vir de resultado de ferramenta; o prompt de sistema exige isso e a avaliação confere.

## 7. Estratégia de avaliação

A qualidade é medida em três camadas, todas versionadas em `evals/`:

| Camada | O que mede | Como | Roda no CI |
|---|---|---|---|
| Recuperação | Se a busca traz o trecho certo | ~40 perguntas com o trecho esperado; métricas recall@5 e MRR | Sim (embeddings locais, determinísticos) |
| Ferramentas | Se o agente escolhe a ferramenta e os argumentos certos | ~30 perguntas com ferramenta e argumentos esperados; o LLM `mock` reproduz as decisões gravadas e a avaliação confere execução, validação e formato | Sim |
| Resposta | Se a resposta final é correta e citada | Fatos esperados (números do seed determinístico do banco) conferidos por regra: o número aparece, a fonte aparece, não há número sem fonte | Sim com `mock`; com LLM real sob demanda |

- O seed do banco base é determinístico, então "clientes afetados pela queda da olt-03" tem um valor exato que entra como resposta esperada.
- O CI falha se recall@5 ou acerto de ferramenta ficarem abaixo do limite definido em `evals/limites.yaml`.
- A avaliação com LLM real roda por `workflow_dispatch`, com a chave em segredo do repositório, e publica o relatório como artifact. Nada no CI depende de serviço pago.
- Casos adversariais: pergunta sem resposta na base, pedido para executar comando em roteador, tentativa de injeção dentro de um runbook. O esperado é recusa ou "não sei".

## 8. Riscos

| Risco | Impacto | Mitigação |
|---|---|---|
| LLM inventa número | Resposta errada passada a cliente | Números só de ferramenta; checagem na avaliação; fonte obrigatória na interface |
| Agente executa ação indevida | Ocorrência aberta por engano | Papel de banco somente leitura; escrita só por proposta + confirmação humana |
| Injeção de prompt via documento | Agente segue instrução escondida num runbook | Documentos tratados como dados no prompt; ferramentas sem efeito colateral; caso de teste dedicado |
| Direitos da documentação do RouterOS | Problema de licença ao copiar texto | Não copiar a documentação; escrever notas próprias e linkar a página oficial |
| Free tier dorme ou some | Demo fora do ar na hora da entrevista | Docker Compose local como caminho principal; GIF/vídeo da demo no README; modo `mock` funciona sem chave |
| Custo de API | Gasto inesperado | `mock` no CI, modelo local como padrão de desenvolvimento, limite de tokens por resposta |
| Escopo cresce demais | Projeto não termina | MVP fechado neste documento; o resto vai para "Depois do MVP" |
| Dados sensíveis | Expor dado real de provedor | Só dados fictícios do seed; nenhum dado do trabalho entra no repositório |

## 9. Stack

| Camada | Tecnologia | Por quê |
|---|---|---|
| Front-end | Next.js (App Router) + TypeScript | Mesmo framework do portal-academico, agora com mais profundidade: streaming, estado de chat, gráficos |
| Estilo | Tailwind CSS | Sistema de espaçamento e cor consistente sem escrever CSS do zero |
| Topologia | React Flow (`@xyflow/react`) | Grafo interativo pronto; layout em camadas a partir da hierarquia POP > OLT > CPE |
| Gráficos | Recharts | Séries de latência e utilização com poucas linhas |
| API | FastAPI + Pydantic v2 | Já usado no telemetria-mikrotik-demo; validação de entrada e saída das ferramentas sai de graça |
| Acesso ao banco | psycopg 3 (SQL explícito) | As consultas pesadas já são funções no banco; ORM não acrescenta nada |
| Banco | PostgreSQL 16 + pgvector | Um banco só para dados de rede e vetores; busca híbrida com `tsvector` nativo |
| Embeddings | Modelo multilingue aberto rodando local (sentence-transformers) | Custo zero, determinístico no CI, bom em português |
| LLM | Adaptador próprio, API compatível com chat completions | Troca de provedor por variável de ambiente; nenhum fornecedor obrigatório |
| Testes | pytest, Vitest, Playwright (fluxo principal) | Unidade no backend e front, um teste de ponta a ponta do chat |
| Infra | Docker Compose, GitHub Actions | Sobe tudo com um comando; CI com Postgres de serviço |

## 10. Custos

| Item | Opção | Custo |
|---|---|---|
| LLM no desenvolvimento | Modelo local via servidor compatível (ex.: Ollama) | Zero |
| LLM no CI | `mock` determinístico | Zero |
| LLM na demo pública | Free tier de alguma API compatível, com limite de tokens | Zero a poucos reais por mês |
| Embeddings | Modelo aberto local | Zero |
| Front-end | Vercel (plano Hobby) | Zero |
| API | Render ou Fly.io (plano gratuito) | Zero |
| Banco | Neon ou Supabase (plano gratuito, ambos com pgvector) | Zero |
| CI | GitHub Actions | Zero dentro da cota |

Se a demo pública ficar cara ou instável, ela roda em modo `mock` com perguntas de exemplo, e a demo completa fica no vídeo.
