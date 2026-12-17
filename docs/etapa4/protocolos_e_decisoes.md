# Protocolos, memória e Human-in-the-Loop na arquitetura multiagente do Bytebank

## (a) A2A x MCP

| Aspecto | A2A (Agent-to-Agent) | MCP (Model Context Protocol) |
|---|---|---|
| **Foco** | Comunicação **entre agentes**: um agente delega uma tarefa a outro agente autônomo | Conexão de **um agente a ferramentas, dados e prompts** externos |
| **Quem conversa** | Agente ↔ agente (pares, cada um com seu próprio LLM e lógica) | Agente (cliente MCP) ↔ servidor de capacidades |
| **Statefulness** | Orientado a **tarefas com ciclo de vida** (submitted, working, input-required, completed, failed). A tarefa pode durar minutos ou dias e ter várias trocas | Chamadas em geral **pontuais**: ferramenta executa e retorna. A sessão mantém o contexto da conexão, mas cada chamada é curta |
| **Descoberta** | **Agent Cards**: nome, descrição, URL, skills, versão e capacidades | Listagem de **tools, resources e prompts** com esquemas de parâmetros |
| **Complexidade** | Maior: negociação de tarefa, streaming, notificações e autenticação entre serviços | Menor: interface padronizada de chamada de função e leitura |
| **Casos de uso** | Orquestração multiagente, delegação entre times ou empresas, tarefas longas | Acesso a APIs, bancos de dados e arquivos, e execução de ações |

**Uso no Bytebank:**
- **A2A entre o supervisor e os agentes especializados.** Cada agente é um serviço isolado, com equipe dona, versão e escala independentes. O supervisor descobre os agentes pelos Agent Cards e delega tarefas. A tarefa de solicitar um cartão Platinum, por exemplo, pode ficar em `input-required` aguardando a aprovação humana, e o A2A modela esse ciclo de vida.
- **MCP entre cada agente e o core bancário.** Os agentes acessam saldo, fatura e políticas (recursos) e executam ações como criar conta e solicitar cartão (ferramentas) pelo mesmo servidor MCP. Assim a integração com os sistemas é escrita uma vez e reutilizada por todos os agentes, com autenticação e auditoria centralizadas.
- Regra de ouro no servidor MCP: **ferramentas fazem mutações** (`criar_conta`, `solicitar_cartao`), **recursos fazem leituras** (`consultar_saldo`, `consultar_fatura`). Ferramentas exigem autorização reforçada e log de auditoria.

## (b) Mecanismos de conectividade do A2A

| Mecanismo | Como funciona | Quando usar |
|---|---|---|
| **Polling** | O cliente consulta periodicamente o status da tarefa (`tasks/get`) | Tarefas simples, ambientes sem conexão persistente; mais simples, porém gera requisições desnecessárias |
| **SSE / streaming** | O servidor mantém a conexão aberta e envia atualizações e trechos da resposta em tempo real | Respostas conversacionais em que o cliente espera ver o texto surgir |
| **Webhook (push notifications)** | O agente chama uma URL do cliente quando a tarefa muda de estado | Tarefas longas e assíncronas, que dependem de humanos ou de sistemas lentos |

**Adoção por agente:**
- **conta_corrente → SSE/streaming:** perguntas de tarifas, Pix e TED são respondidas em segundos, e o streaming melhora a experiência no chat.
- **cartao_credito → webhook:** a solicitação de cartão, principalmente o Platinum, depende de análise de crédito e aprovação humana que podem levar horas. O webhook avisa o supervisor quando a tarefa termina, sem manter conexão aberta. Para dúvidas simples de anuidade, o supervisor pode usar polling curto.
- **suporte → SSE/streaming:** atendimento conversacional. A contestação de fraude abre uma tarefa que passa a ser acompanhada por webhook depois do encaminhamento ao analista.

## (c) Tipos de memória

| Tipo | O que guarda | Aplicação no chatbot do Bytebank |
|---|---|---|
| **Semântica** | Fatos e conhecimento geral, independentes de quando foram aprendidos | Base de políticas no ChromaDB (RAG) e fatos do cliente, como "possui cartão Gold" e "prefere contato por e-mail", consultados via MCP |
| **Episódica** | Experiências e interações passadas, com data e contexto | Histórico das conversas anteriores: "na semana passada, o cliente contestou uma compra e o caso ainda está em análise". Permite retomar o assunto sem que o cliente repita tudo. Retida conforme a LGPD, com prazo e finalidade definidos |
| **Procedural** | Como executar tarefas: regras, passos e instruções | Prompts dos agentes, fluxos (ex.: passos para bloquear cartão) e regras de negócio (ex.: Platinum exige aprovação humana). Evolui quando os procedimentos são refinados, sob versionamento |

## (d) Fluxo de Human-in-the-Loop: aprovação de cartão Platinum

```mermaid
sequenceDiagram
    actor C as Cliente
    participant S as Supervisor
    participant A as Agente cartao_credito
    participant G as Grafo (checkpointer)
    actor H as Analista de crédito
    C->>S: "Quero o cartão Platinum"
    S->>A: A2A: tarefa solicitar_cartao(Platinum)
    A->>A: Verifica requisitos via MCP (renda >= R$15.000 ou investimentos > R$100.000)
    A->>G: Chega ao nó "efetivar_solicitacao" (interrupt_before)
    G->>G: Salva snapshot (thread_id, dados do pedido, análise)
    A-->>S: Tarefa em "input-required"
    S-->>C: "Sua solicitação está em análise. Avisaremos em breve."
    G->>H: Notifica a fila de aprovação com o resumo do pedido
    alt Aprovado
        H->>G: update_state(decisao="aprovado")
        G->>A: Retoma do snapshot e executa solicitar_cartao (ferramenta MCP)
        A-->>S: Webhook: tarefa "completed"
        S-->>C: "Seu cartão Platinum foi aprovado!"
    else Rejeitado
        H->>G: update_state(decisao="rejeitado", motivo=...)
        G->>A: Retoma e segue para o nó "cancelar"
        A-->>S: Webhook: tarefa "completed" (rejeitada)
        S-->>C: Informa a decisão, o motivo e alternativas (ex.: cartão Gold)
    end
```

1. **interrupt_before:** o grafo é compilado com `interrupt_before=["efetivar_solicitacao"]`. A execução para **antes** da mutação (a ferramenta `solicitar_cartao`), e nenhuma ação irreversível acontece sem humano.
2. **Snapshot:** o checkpointer salva o estado completo, com dados do pedido, resultado da verificação de requisitos e `thread_id`. Esse é o registro auditável do que o analista viu.
3. **Decisão humana:** o analista revisa o pedido e registra a decisão com `graph.update_state(config, {"decisao": ...})`, ou pode corrigir campos antes de aprovar.
4. **Retomada ou cancelamento:** `graph.invoke(None, config)` retoma a partir do snapshot. Uma aresta condicional lê `decisao`: se for `aprovado`, executa a solicitação, e se for `rejeitado`, vai para o nó de cancelamento, que comunica o cliente. Se não houver decisão no prazo (ex.: 48 horas), a tarefa é escalada para a coordenação.
