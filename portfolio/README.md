# Olá, eu sou a Raquel Pontes 👋

**Economista, cientista de dados e professora** · Porto Alegre, RS

## Sobre mim

Sou economista e econometrista, doutora em Economia Aplicada pela UFV, com pós-doutorado em Economia na UFRGS/Itaú. Trabalho como cientista de dados especialista no SENAI-RS, sou professora na Escola de Gestão e Negócios da Unisinos e atuo como consultora.

Meu trabalho fica entre o rigor da econometria e a prática da inteligência artificial: transformar dados em decisões que possam ser explicadas, auditadas e confiáveis. Hoje me dedico a agentes de IA, RAG e governança de IA, com foco em aplicações responsáveis em setores regulados.

**Áreas:** ciência de dados · econometria · IA generativa · RAG e agentes · governança de IA · ensino

---

## Projetos em destaque

### 1. Bytebank: ecossistema de agentes de IA para atendimento bancário

🔗 **Repositório:** [github.com/raquelpereirapontes/bytebank-agentes-ia](https://github.com/raquelpereirapontes/bytebank-agentes-ia)

#### Motivação

Em um banco digital, uma resposta errada de um chatbot não é só um erro de texto. Uma taxa ou um prazo inventado vira promessa ao cliente, reclamação no Banco Central e risco regulatório. Eu queria mostrar que é possível usar IA generativa em atendimento bancário com **precisão, rastreabilidade e governança**, e não só com fluência.

#### O problema

O Bytebank (banco fictício) recebia perguntas repetitivas sobre conta corrente, cartões, suporte e segurança. As respostas dependiam de 50 trechos de políticas espalhados por cinco áreas, com uma complicação: **21 desses trechos são de uso interno** (critérios de crédito, SLAs, regras de segurança) e não podem chegar ao cliente. Cada atendente respondia de um jeito, e um LLM sozinho tenderia a "completar" o que não sabe.

#### A solução

Um ecossistema em três camadas:

1. **Governança antes do código.** Defini os papéis do time (engenharia de dados, ciência de dados, engenharia de IA, DPO, produto e segurança), a carreira em Y, os princípios éticos (LGPD, imparcialidade, transparência, explicabilidade, reprodutibilidade e responsabilidade), a política contra alucinações e os quatro pilares de LLM Ops aplicados ao banco.
2. **Pipeline RAG com fonte e controle de acesso.** As respostas são geradas apenas a partir das políticas oficiais, com citação do trecho usado. Cada chunk carrega metadados (`id`, `dominio`, `secao`, `nivel_acesso`, `categoria`), e o chatbot de clientes filtra só trechos públicos.
3. **Arquitetura multiagente.** Um supervisor classifica a intenção e encaminha a pergunta ao agente especialista (conta corrente, cartão de crédito ou suporte). Decisões de alto impacto, como aprovar um cartão Platinum ou tratar uma contestação de fraude, param para revisão humana.

#### Arquitetura

**Pipeline RAG.** Ingestão: CSV → documentos com metadados → chunking recursivo (500 caracteres, overlap 100) → categoria semântica → embeddings multilíngues locais → ChromaDB. Consulta: busca por similaridade (k=8) com filtro de acesso → re-ranking com LLM (top 4) → resposta com `source_documents`.

<img src="https://raw.githubusercontent.com/raquelpereirapontes/bytebank-agentes-ia/main/docs/img/pipeline_rag.png" alt="Pipeline RAG do Bytebank" width="420">

**Arquitetura multiagente.** Front-end Gradio → BFA (Backend for Agents) com supervisor, catálogo de Agent Cards, memória e checkpointer → agentes especializados isolados, conectados por **A2A** → servidor **MCP** que separa ferramentas (mutações: `criar_conta`, `solicitar_cartao`), recursos (leituras: `consultar_saldo`, `consultar_fatura`) e prompts → pontos de **Human-in-the-Loop** com `interrupt_before` e snapshots para retomada e auditoria.

<img src="https://raw.githubusercontent.com/raquelpereirapontes/bytebank-agentes-ia/main/docs/img/arquitetura_multiagente.png" alt="Arquitetura multiagente do Bytebank" width="720">

**Fluxo de aprovação humana do cartão Platinum.** O grafo pausa antes da solicitação, salva o estado, o analista decide e a execução retoma (aprovação) ou segue para o cancelamento (rejeição).

<img src="https://raw.githubusercontent.com/raquelpereirapontes/bytebank-agentes-ia/main/docs/img/hitl_platinum.png" alt="Fluxo HITL do cartão Platinum" width="720">

#### Tecnologias

| Camada | Tecnologia | Por que |
|---|---|---|
| Linguagem | Python 3.10+ | Ecossistema de IA e dados |
| Orquestração de LLM | LangChain | Carregamento, splitters, retriever e prompts |
| Multiagente | LangGraph (`StateGraph`) | Roteamento condicional, estado tipado (`TypedDict`), checkpoints e HITL |
| Vector store | ChromaDB | Persistência e filtro por metadados nativos, roda dentro da infraestrutura do banco |
| Embeddings | `paraphrase-multilingual-MiniLM-L12-v2` (Sentence Transformers) | Open source, local e multilíngue: dados internos não saem do ambiente |
| LLM | GPT-4o-mini ou Gemini (configurável) | Bom custo-benefício para respostas de política, com temperatura 0 |
| Saída estruturada | Pydantic | Notas de re-ranking, veredito do juiz e classificação de intenção validados |
| Interface | Gradio | Protótipo rápido mostrando a intenção detectada e a resposta |
| Protocolos | A2A e MCP | Agentes como serviços independentes, integrações reutilizáveis com o core |
| Documentação | Markdown, Mermaid, ADR | Diagramas versionados junto com o código |

#### Desafios técnicos e como resolvi

- **RAG ou fine-tuning?** Em vez de assumir que RAG é sempre melhor, registrei a decisão em um ADR comparando custo, atualização do conhecimento, rastreabilidade, controle de acesso e latência. O RAG venceu porque as políticas mudam e precisam de fonte. O fine-tuning ficou reservado para estilo e tom, nunca para fatos.
- **Privacidade x qualidade dos embeddings.** Modelos proprietários costumam recuperar melhor, mas enviariam trechos internos a terceiros. Escolhi um modelo open source local e deixei o provedor configurável, para comparar com dados fictícios.
- **Vazamento de informação interna.** A busca vetorial não distingue público de interno. Resolvi com o metadado `nivel_acesso` aplicado como filtro **antes** da busca, e não depois da resposta.
- **Metadados automáticos também erram.** A categorização por palavras-chave classificou um trecho de férias como "suporte" porque "legi**sla**ção" contém "sla". O teste revelou o erro, e a correção foi usar termos mais específicos e definir uma ordem de prioridade entre as categorias.
- **Medir qualidade de verdade.** Criei um gabarito com 10 perguntas e um LLM juiz com saída estruturada, e comparei respostas com e sem RAG. Também medi se a fonte correta estava entre as recuperadas (hit rate@4), para saber se um erro vinha da busca ou da geração.
- **Testar sem depender de API.** Criei um modo offline (embeddings por contagem de palavras e classificação por palavras-chave) para validar o fluxo de ponta a ponta sem custo, separado da avaliação real.
- **Onde a IA não deve decidir sozinha.** Modelei o HITL antes de qualquer mutação irreversível, com snapshot do estado para retomar o fluxo e auditar a decisão.

#### Aprendizados

- **Governança é requisito de arquitetura, não um anexo.** Definir níveis de acesso, papéis e pontos de intervenção humana logo no início mudou o desenho do pipeline e evitou retrabalho.
- **A qualidade do RAG nasce na ingestão.** Chunking, metadados e curadoria pesam mais na resposta do que a escolha do LLM.
- **Toda resposta precisa de uma fonte auditável.** Em setores regulados, o "porquê" da resposta vale tanto quanto a resposta.
- **Avaliar é parte do produto.** Sem gabarito e métricas, não há como saber se uma mudança de prompt ou de modelo melhorou ou piorou o sistema.
- **Separar responsabilidades escala.** Agentes por domínio, A2A entre agentes e MCP para sistemas deixam cada parte evoluir sem quebrar as outras.

#### Próximos passos

- Rodar a avaliação com embeddings e LLM reais e comparar configurações de `k` e de modelo de embeddings.
- Ligar os agentes simulados ao pipeline RAG filtrado por domínio.
- Implementar o checkpointer e o `interrupt_before` do fluxo Platinum no protótipo.
- Monitorar custo, latência e taxa de encaminhamento a humano.

---

## Contato

- 📧 E-mail: seu.email@exemplo.com
- 💼 LinkedIn: [linkedin.com/in/SEU-PERFIL](https://www.linkedin.com/in/SEU-PERFIL)
- 🐙 GitHub: [github.com/raquelpereirapontes](https://github.com/raquelpereirapontes)
