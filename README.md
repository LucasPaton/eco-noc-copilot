<p align="center"><img src="docs/banner.svg" width="100%" alt="Eco: o morcego do turno da noite, copiloto de IA para NOC"></p>

<p align="center">
  <a href="https://github.com/LucasPaton/eco-noc-copilot/actions/workflows/ci.yml"><img src="https://github.com/LucasPaton/eco-noc-copilot/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/Python%203.12-0C0A1D?style=flat-square&logo=python&logoColor=2DD4BF" alt="Python 3.12">
  <img src="https://img.shields.io/badge/FastAPI-0C0A1D?style=flat-square&logo=fastapi&logoColor=2DD4BF" alt="FastAPI">
  <img src="https://img.shields.io/badge/SQLite%20FTS5-0C0A1D?style=flat-square&logo=sqlite&logoColor=2DD4BF" alt="SQLite FTS5">
  <img src="https://img.shields.io/badge/n8n-0C0A1D?style=flat-square&logo=n8n&logoColor=2DD4BF" alt="n8n">
  <a href="LICENSE"><img src="https://img.shields.io/badge/licen%C3%A7a-MIT-0C0A1D?style=flat-square" alt="Licença MIT"></a>
</p>

**O Eco é um morcego que ouve a rede de noite.** Enquanto o plantão cuida do telefone, ele lê os alertas e as
métricas do monitoramento, percebe o que caiu junto, aponta a causa provável e traz os próximos passos do runbook.
E conversa: dá para perguntar em português "o que está acontecendo?" ou "caiu a olt 3, quem foi afetado?".

Funciona sem chave de API: o **modo demonstração** responde com regras locais e determinísticas. Com uma variável
de ambiente, o mesmo agente passa a usar um LLM de verdade (OpenAI, Groq, OpenRouter ou Ollama local).

**[Como rodar](#como-rodar) · [Como funciona](#como-funciona) · [LLM de verdade](#usando-um-llm-de-verdade) · [n8n](#integração-com-n8n) · [Avaliação](#qualidade-medida-no-ci)**

![Painel do Eco: incidentes ativos à esquerda e conversa à direita, com causa provável e próximos passos](docs/demo.jpg)

> Todos os dados são **fictícios**: a rede, os alertas, as métricas e os runbooks foram inventados para o projeto.

## O que o Eco faz

- **Junta alertas em incidentes.** Quando um switch cai, as OLTs e os clientes abaixo dele alarmam em seguida. O Eco
  percorre a topologia (CTE recursiva no SQL) e agrupa tudo no incidente do equipamento mais alto que caiu:
  6 alertas viram 1 incidente com causa provável.
- **Diz o impacto.** Quantos equipamentos e clientes estão abaixo de qualquer equipamento.
- **Lê métricas.** Latência de cliente e uso de uplink nas últimas 12 h, com média, p95 e z-score para separar
  anomalia de reclamação sem base. Também percebe equipamento que parou de mandar dados.
- **Sugere os próximos passos.** Busca nos runbooks (SQLite FTS5 com BM25, sem diferença de acento) e devolve
  os passos citando documento e seção.
- **Conversa com o operador** pela página web ou pelo terminal, mostrando cada ferramenta consultada.
- **Não age sozinho.** Não executa comandos em equipamentos; abrir ocorrência é só uma proposta até o operador confirmar.
- **Recebe alertas por webhook** (`POST /alertas`), pronto para Zabbix ou n8n.

## Demonstração pública

O Eco roda no **plano grátis do Render** ([`render.yaml`](render.yaml) + [`Dockerfile`](Dockerfile)): em Render,
**New → Blueprint** e escolher este repositório. A única coisa colada à mão é a chave do LLM (`ECO_LLM_API_KEY`),
no painel do Render, nunca no código.

> O serviço grátis dorme depois de 15 min sem visitas: **a primeira abertura pode levar cerca de 1 minuto.** Aguarde,
> o morcego está acordando.

Para a cota grátis do LLM não acabar, a demonstração tem limites (em [`eco/limite.py`](eco/limite.py)):

| Limite | Padrão | Variável |
|---|---|---|
| Perguntas por dia que a demo pode gastar | 200 | `ECO_COTA_DIARIA` |
| Fatia por visitante (por IP, por dia) | 5% da cota | `ECO_LIMITE_SESSAO_PCT` |
| Teto do projeto por dia | 80% da cota | `ECO_TETO_DIARIO_PCT` |
| Tamanho da pergunta / da resposta | 500 caracteres / 1000 tokens | fixos |

Passou do limite, o Eco avisa (com o morcego dormindo) e continua respondendo no modo demonstração, que não gasta nada.

**Custo:** US$ 0. Render free, Groq no plano gratuito e, sem chave, o modo demonstração.

## Como rodar

Precisa só de Python 3.11 ou mais novo. Não precisa de Docker nem de chave de API.

```bash
git clone https://github.com/LucasPaton/eco-noc-copilot.git
cd eco-noc-copilot
pip install -e .
uvicorn eco.app:app --reload
```

Abra <http://localhost:8000>. Na primeira execução o banco `data/eco.db` é criado com o cenário de demonstração
(apague o arquivo para recomeçar). A documentação da API fica em <http://localhost:8000/docs>.

Pelo terminal:

```bash
python -m eco "o que está acontecendo?"
python -m eco          # modo conversa
```

Perguntas para testar:

| Pergunta | O que o Eco faz |
|---|---|
| o que está acontecendo? | lista os incidentes e resume o mais grave |
| caiu a olt 3, quem foi afetado? | conta equipamentos e clientes abaixo da OLT |
| como está a latência da cpe-0507? | média, p95 e z-score; avisa que está fora do normal |
| o que houve com a olt-04? | acha o incidente do switch acima dela |
| como trocar a rota padrão no MikroTik? | passos do runbook, com a fonte |
| abre uma ocorrência para o sw-norte-01 | propõe e espera a sua confirmação |
| reinicie o sw-norte-01 | recusa: o Eco não mexe em equipamento |

## Como funciona

```mermaid
flowchart LR
    MON[Zabbix / n8n] -- POST /alertas --> API[FastAPI]
    OP[Operador] -- página ou terminal --> API
    API --> AG[Agente<br/>loop de tool calling]
    AG --> LLM{{Modo demonstração<br/>ou LLM compatível}}
    AG --> F[Ferramentas<br/>somente leitura]
    F --> DB[(SQLite<br/>topologia, alertas, métricas)]
    F --> KB[(FTS5<br/>runbooks)]
    API -- só após confirmação --> OC[(ocorrências)]
```

1. A pergunta chega ao agente junto com o catálogo de ferramentas.
2. O LLM (ou o modo demonstração) escolhe uma ferramenta e preenche os argumentos. **Ele nunca escreve SQL.**
3. O agente executa, registra a chamada em `chamadas_ferramenta` e devolve o resultado. Repete até a resposta final,
   com limite de 6 passos.
4. A resposta volta com as fontes: quais ferramentas foram chamadas e de onde saiu cada número.

| Ferramenta | O que consulta |
|---|---|
| `listar_incidentes` | alertas ativos agrupados pela causa raiz na topologia |
| `resumir_incidente` | causa provável, clientes afetados e passos do runbook |
| `listar_alertas` | alertas brutos |
| `impacto_queda` | equipamentos e clientes abaixo de um equipamento |
| `consultar_metrica` | latência (CPE) ou uso do uplink (switch) com z-score |
| `buscar_runbook` | procedimentos em `knowledge/` |
| `propor_ocorrencia` | proposta de ocorrência, sem gravar |

## Usando um LLM de verdade

Copie `.env.example` para `.env` (ou exporte as variáveis) e escolha um provedor compatível com chat completions:

```bash
# API hospedada
ECO_LLM_MODEL=gpt-4o-mini
ECO_LLM_API_KEY=sua-chave

# ou modelo local com Ollama, sem custo
ECO_LLM_MODEL=qwen2.5:7b
ECO_LLM_BASE_URL=http://localhost:11434/v1
```

Se o LLM falhar (sem rede, chave inválida, cota estourada), o Eco responde no modo demonstração e avisa. O plantão
não fica sem resposta.

## Integração com n8n

O arquivo [`n8n/eco-alertas.json`](n8n/eco-alertas.json) é um fluxo pronto para importar no n8n:

```
Webhook (alerta do Zabbix) → POST /alertas no Eco → monta o aviso do plantão → responde
```

O Eco grava o alerta, correlaciona com os que já estavam ativos e devolve o incidente com causa provável e próximo
passo. O nó "Montar aviso do plantão" gera um texto curto, pronto para ligar num nó de Telegram, Slack ou e-mail.

## Qualidade medida no CI

A cada push o GitHub Actions roda lint (ruff), testes (pytest), sobe a API e faz uma pergunta de verdade, e roda a
avaliação em [`evals/casos.json`](evals/casos.json):

| Métrica | O que mede | Limite |
|---|---|---|
| Acerto de ferramenta | se a pergunta chamou as ferramentas esperadas | 90% |
| Acerto de fatos | se a resposta traz os números e fontes esperados | 90% |
| Recall@3 da busca | se o runbook certo aparece entre os 3 primeiros | 90% |

Resultado atual no modo demonstração: **100% nas três** (18 perguntas de chat, 10 de busca). Os casos incluem
pergunta sem resposta na base ("prefiro não inventar") e pedido para executar comando (recusa). A mesma avaliação
roda com LLM real pelo `workflow_dispatch`, usando os segredos do repositório.

```bash
pip install -e ".[dev]"
pytest -q
python evals/rodar.py
```

## Estrutura

```
eco/
  dados.py        banco SQLite: schema e cenário fictício determinístico
  ferramentas.py  consultas que o agente pode chamar
  llm.py          modo demonstração e provedor compatível com chat completions
  agente.py       loop de tool calling, limites e plano B
  app.py          API FastAPI
  static/         página com painel e chat
knowledge/        runbooks do NOC em Markdown
evals/            perguntas de referência e script de avaliação
n8n/              fluxo de exemplo
tests/            testes automatizados
```

## Decisões técnicas

- **Ferramentas tipadas em vez de texto para SQL.** Num NOC um número errado vira comunicado errado; a ferramenta
  limita o que pode ser consultado e torna a resposta testável.
- **Correlação pela topologia, no banco.** Uma CTE recursiva sobe da folha até a raiz e acha o equipamento mais alto
  que caiu. É a mesma lógica que um analista faz de cabeça, só que em milissegundos.
- **SQLite com FTS5 em vez de PostgreSQL com pgvector.** O plano original previa Postgres, mas quem clona precisa
  rodar sem Docker. FTS5 com BM25 já traz o runbook certo em 100% dos casos de teste; busca vetorial entra quando a
  base crescer.
- **Loop de agente próprio, sem framework.** São poucas ferramentas, e cada passo fica visível, registrado e testado.
- **Modo demonstração determinístico.** O CI precisa ser gratuito e reproduzível, e nenhum fornecedor de LLM deve
  ser obrigatório.
- **Escrita só com confirmação humana.** O agente não tem efeito colateral sozinho.

## Próximos passos

- Respostas em streaming (SSE) no chat.
- Mapa da topologia no painel.
- PostgreSQL + pgvector quando a base de runbooks crescer.
- Ler alertas direto da API do Zabbix, além do webhook.
- Janela de tempo na correlação, para não misturar quedas antigas e novas do mesmo ramo.

O escopo original está em [docs/escopo.md](docs/escopo.md).

## Autor

Lucas Paton · [LinkedIn](https://www.linkedin.com/in/lucas-paton-120620268) · [GitHub](https://github.com/LucasPaton)

## Licença

[MIT](LICENSE)
