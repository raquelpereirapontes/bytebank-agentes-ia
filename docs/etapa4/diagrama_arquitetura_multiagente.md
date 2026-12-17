# Arquitetura multiagente do Bytebank

```mermaid
flowchart TB
    U(["Cliente"]) --> FE["(a) Front-end<br/>Gradio / Streamlit"]

    subgraph BFA["(b) BFA · Backend for Agents"]
        direction LR
        CAT[("(d) Catálogo de agentes<br/>Agent Cards")]
        SUP{{"Supervisor / roteador<br/>classifica a intenção (LLM)"}}
        SINT["Síntese da<br/>resposta final"]
        MEM[("Memória<br/>semântica · episódica<br/>procedural")]
        SNAP[("(h) 📸 Checkpointer<br/>snapshot após cada nó<br/>e antes de cada HITL")]
        CAT -- "descoberta" --> SUP
        MEM <--> SUP
        SUP --> SINT
        SUP -.-> SNAP
    end

    FE <--> SUP
    SINT --> FE

    subgraph AGENTES["(c) Agentes especializados · serviços isolados"]
        direction LR
        CC["Agente conta_corrente<br/>A2A · streaming SSE"]
        CR["Agente cartao_credito<br/>A2A · webhook"]
        SP["Agente suporte<br/>A2A · streaming SSE"]
    end

    SUP == "(e) A2A: envia tarefa / recebe resultado" ==> AGENTES

    subgraph HITL["(g) Human-in-the-Loop"]
        direction LR
        H1["👤 Analista de crédito<br/>cartão Platinum ou<br/>limite acima de R$20.000"]
        H2["👤 Analista antifraude<br/>contestação de fraude"]
    end

    CR -. "interrupt_before → snapshot<br/>retoma após decisão" .-> H1
    SP -. "interrupt_before → snapshot<br/>retoma após decisão" .-> H2

    subgraph MCP["(f) Servidor MCP · Bytebank Core"]
        direction LR
        T["🔧 Ferramentas · mutações<br/>criar_conta · solicitar_cartao<br/>bloquear_cartao · abrir_contestacao"]
        R["📄 Recursos · leitura<br/>consultar_saldo · consultar_fatura<br/>politicas://dominio (RAG)"]
        P["💬 Prompts<br/>resposta_padrao_banco<br/>explicacao_tarifas"]
    end

    AGENTES == "MCP" ==> MCP
```

## Agent Cards (catálogo de agentes)

```json
[
  {
    "name": "bytebank-conta-corrente",
    "description": "Abertura e encerramento de conta, tarifas, TED, Pix, empréstimo pessoal, investimentos e portabilidade de salário.",
    "url": "https://agents.bytebank.internal/agents/conta-corrente",
    "version": "1.0.0",
    "capabilities": {"streaming": true, "pushNotifications": false},
    "skills": [
      {"id": "tarifas_conta", "name": "Tarifas e transferências", "description": "Explica tarifas, TED e limites de Pix"},
      {"id": "abertura_conta", "name": "Abertura de conta", "description": "Requisitos e abertura via ferramenta criar_conta"},
      {"id": "emprestimo", "name": "Empréstimo pessoal", "description": "Condições e simulação de empréstimo"}
    ]
  },
  {
    "name": "bytebank-cartao-credito",
    "description": "Modalidades de cartão, anuidade, limite, fatura, pontos, compras internacionais e solicitação de cartão.",
    "url": "https://agents.bytebank.internal/agents/cartao-credito",
    "version": "1.0.0",
    "capabilities": {"streaming": false, "pushNotifications": true},
    "skills": [
      {"id": "anuidade", "name": "Anuidade e isenção", "description": "Valores e regras de isenção por modalidade"},
      {"id": "solicitar_cartao", "name": "Solicitação de cartão", "description": "Solicita cartão; Platinum exige aprovação humana"},
      {"id": "fatura", "name": "Fatura", "description": "Vencimento, pagamento mínimo e juros"}
    ]
  },
  {
    "name": "bytebank-suporte",
    "description": "Canais de atendimento, reclamações, ouvidoria, bloqueio, fraude e contestação, senhas e LGPD.",
    "url": "https://agents.bytebank.internal/agents/suporte",
    "version": "1.0.0",
    "capabilities": {"streaming": true, "pushNotifications": false},
    "skills": [
      {"id": "canais", "name": "Canais de atendimento", "description": "Informa canais, horários e ouvidoria"},
      {"id": "contestacao", "name": "Contestação de transação", "description": "Abre contestação; fraude exige analista"},
      {"id": "lgpd", "name": "Direitos LGPD", "description": "Exclusão de dados e contato do DPO"}
    ]
  }
]
```

## Onde os snapshots são capturados

O checkpointer do LangGraph salva o estado após **cada nó** (classificação, agente, síntese) e, obrigatoriamente, **antes de cada ponto de HITL** (`interrupt_before`). Isso permite retomar a execução depois da decisão humana, reproduzir uma conversa para depuração ("time travel") e auditar qual estado levou a cada resposta.
