# Bytebank · Ecossistema de agentes de IA para atendimento digital

> Projeto do Checkpoint Especialista em IA, Nível 2 (Alura). Dados fictícios.

## A história

O Bytebank é um banco digital que recebe milhares de perguntas por dia: quanto custa uma TED, qual a anuidade do cartão Gold, como contestar uma compra. As respostas estavam espalhadas em documentos de várias áreas, e cada atendente respondia de um jeito. Um chatbot comum resolveria a escala, mas criaria outro risco: um LLM que **inventa** uma taxa ou um prazo vira promessa ao cliente e problema regulatório.

O desafio foi construir um atendimento com IA que fosse **preciso, rastreável e governado**. As respostas são ancoradas nas políticas oficiais (RAG), cada pergunta vai para um agente especialista no assunto, e as decisões de alto impacto, como aprovar um cartão Platinum, passam por uma pessoa.

## O que foi construído

| Etapa | Entregável | Arquivo |
|---|---|---|
| 1 | Composição do time de IA e carreira em Y | [`docs/etapa1/composicao_time_ia.xlsx`](docs/etapa1/composicao_time_ia.xlsx) |
| 1 | Princípios éticos, alucinações e LLM Ops | [`docs/etapa1/principios_eticos_conformidade.md`](docs/etapa1/principios_eticos_conformidade.md) |
| 1 | README de portfólio (GitHub Pages) | [`portfolio/README.md`](portfolio/README.md) |
| 2 | Diagrama da pipeline RAG | [`docs/etapa2/diagrama_pipeline_rag.md`](docs/etapa2/diagrama_pipeline_rag.md) |
| 2 | Glossário técnico (20 termos) | [`docs/etapa2/glossario_tecnico.xlsx`](docs/etapa2/glossario_tecnico.xlsx) |
| 2 | ADR: RAG x fine-tuning, embeddings e metadados | [`docs/etapa2/ADR-001-rag-para-politicas.md`](docs/etapa2/ADR-001-rag-para-politicas.md) |
| 3 | Pipeline RAG com metadados e re-ranking | [`src/rag_pipeline.py`](src/rag_pipeline.py) |
| 3 | Avaliação com LLM como juiz (10 perguntas) | [`src/avaliacao.py`](src/avaliacao.py) → `resultados/avaliacao.md` |
| 4 | Diagrama da arquitetura multiagente e Agent Cards | [`docs/etapa4/diagrama_arquitetura_multiagente.md`](docs/etapa4/diagrama_arquitetura_multiagente.md) |
| 4 | A2A x MCP, conectividade, memória e HITL | [`docs/etapa4/protocolos_e_decisoes.md`](docs/etapa4/protocolos_e_decisoes.md) |
| 4 | Grafo multiagente (LangGraph) | [`src/grafo_multiagente.py`](src/grafo_multiagente.py) |
| 4 | Interface Gradio | [`src/app_gradio.py`](src/app_gradio.py) |

## Arquitetura

**Pipeline RAG**

![Pipeline RAG](docs/img/pipeline_rag.png)

**Arquitetura multiagente**

![Arquitetura multiagente](docs/img/arquitetura_multiagente.png)

## Tecnologias

Python 3.10+ · LangChain · LangGraph · ChromaDB · Sentence Transformers (embeddings multilíngues locais) · OpenAI GPT-4o-mini ou Google Gemini · Pydantic · Gradio · Mermaid

## Como executar

```bash
git clone https://github.com/raquelpereirapontes/bytebank-agentes-ia.git
cd bytebank-agentes-ia
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # preencha a chave do provedor escolhido

cd src
python rag_pipeline.py        # indexa as políticas e roda os testes do retriever e do RAG
python avaliacao.py           # avalia com e sem RAG e gera resultados/avaliacao.md
python grafo_multiagente.py   # testa o roteamento e imprime o grafo em Mermaid
python app_gradio.py          # interface em http://127.0.0.1:7860
```

Sem chave de API, é possível rodar um teste de fumaça com `LLM_PROVIDER=offline EMBEDDINGS_PROVIDER=offline` (embeddings por contagem de palavras e classificação por palavras-chave). Ele valida o funcionamento de ponta a ponta, mas não mede qualidade. Saída de exemplo em [`resultados/teste_fumaca_offline.txt`](resultados/teste_fumaca_offline.txt).

## Decisões principais

- **RAG em vez de fine-tuning:** as políticas mudam com frequência e cada resposta precisa citar a fonte. Os trade-offs estão no ADR-001.
- **Embeddings open source locais:** parte das políticas é `interno` e não deve sair do ambiente do banco.
- **Metadado `nivel_acesso`:** o chatbot de clientes filtra apenas trechos `publico`.
- **Re-ranking com LLM:** recupera 8 trechos, reordena por relevância e usa os 4 melhores.
- **Roteamento explícito e auditável:** o supervisor usa saída estruturada (domínio, confiança e motivo), com definições, regras de desempate (ex.: fraude vai para o suporte, mesmo envolvendo cartão ou Pix) e exemplos. Confiança abaixo de 0,6 ou domínio inválido levam ao agente de suporte. Sem LLM, o supervisor usa palavras-chave com pesos. A tabela `ROTAS` liga a classificação ao nó de destino, e cada decisão fica registrada no estado.
- **A2A entre agentes, MCP para sistemas:** os agentes são serviços independentes, e as integrações com o core bancário são escritas uma vez.
- **Human-in-the-Loop** antes de toda mutação de alto impacto (cartão Platinum, contestação de fraude).

## Desafios e aprendizados

- **Chunking:** as políticas são curtas, então cada uma vira um chunk inteiro. O separador recursivo e o overlap ficam preparados para documentos longos, onde um corte de tamanho fixo quebraria as regras ao meio.
- **Categorias por palavra-chave:** a ordem das regras importa. Um trecho de férias foi classificado como "suporte" porque "legi**sla**ção" contém "sla", e a correção foi buscar termos mais específicos. É uma lembrança de que metadados automáticos também precisam ser testados.
- **Avaliação:** a acurácia sozinha não basta. Medir se a fonte certa estava entre as recuperadas (hit rate@4) mostra se um erro veio da busca ou da geração.
- **Governança desde o início:** definir papéis, níveis de acesso e pontos de intervenção humana antes do código evitou retrabalho na arquitetura.

## Estrutura

```
├── data/politicas_bytebank.csv
├── docs/
│   ├── etapa1/   governança, time e princípios éticos
│   ├── etapa2/   diagrama RAG, glossário e ADR
│   ├── etapa4/   arquitetura multiagente e protocolos
│   └── img/      diagramas exportados (PNG e fonte .mmd)
├── src/          pipeline RAG, avaliação, grafo multiagente e interface
├── resultados/   saídas dos testes e da avaliação
└── portfolio/    README de apresentação pessoal
```
