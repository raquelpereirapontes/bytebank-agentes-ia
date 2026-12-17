# Princípios éticos e conformidade do projeto de agentes de IA do Bytebank

> Documento fundacional da governança do ecossistema de agentes de IA para atendimento digital.
> Versão 1.0 · Responsável (A): Liderança de Dados e IA · Revisão: semestral ou a cada mudança regulatória.

## 1. Princípios éticos

| Princípio | O que significa no Bytebank | Como é garantido na prática |
|---|---|---|
| **Privacidade e LGPD** | Dados pessoais de clientes só são tratados com base legal, para a finalidade informada e no mínimo necessário. | Os agentes respondem com base em políticas, sem acessar dados pessoais desnecessários. Os chunks têm metadado `nivel_acesso` e o chatbot de clientes só recupera trechos `publico`. Embeddings gerados por modelo open source executado no ambiente do banco, então os textos internos não vão para terceiros. Logs de conversa são anonimizados. O DPO valida cada novo caso de uso (RIPD quando houver dado pessoal). |
| **Imparcialidade** | Nenhum grupo de clientes recebe atendimento ou informação pior por idade, gênero, raça, região ou renda. | O assistente informa políticas, mas não decide crédito. Decisões de crédito passam por modelo auditado e por revisão humana (Human-in-the-Loop). Testes periódicos com perguntas equivalentes formuladas por perfis diferentes. |
| **Transparência** | O cliente sabe que fala com uma IA e o que ela pode ou não fazer. | Aviso no início de toda conversa. Opção de falar com atendente humano a qualquer momento. Limitações publicadas (ex.: "não aprovo crédito"). |
| **Explicabilidade** | Toda resposta pode ser explicada a partir de uma fonte. | O RAG devolve os `source_documents` com `id`, domínio e seção, e a resposta cita os ids usados. Decisões automatizadas têm o motivo registrado, para atender ao direito de revisão (art. 20 da LGPD). |
| **Reprodutibilidade** | Uma resposta dada ontem pode ser reconstruída hoje. | Versionamento do código (Git), da base de políticas, do modelo e dos prompts. Temperatura 0 nas respostas de política. Registro de qual versão de base e de prompt gerou cada resposta. Snapshots do estado dos agentes (LangGraph). |
| **Responsabilidade** | Há sempre uma pessoa responsável por cada componente e por cada decisão. | Matriz de papéis (ver `composicao_time_ia.xlsx`): dono da base de políticas, dono do modelo, DPO e aprovação humana em decisões de alto impacto. Incidentes reportados ao CSIRT. |

## 2. Tratamento de alucinações

**Alucinação** é quando o modelo gera conteúdo plausível, bem escrito e convincente, mas factualmente incorreto, como informar uma anuidade ou um prazo que não existem. Ela é diferente de um erro de processamento (timeout, falha de API), porque a saída parece correta. Em banco, uma alucinação pode virar promessa ao cliente, prejuízo financeiro e risco regulatório.

### 2.1 Três fatores que contribuem para alucinações

1. **Dados de treinamento:** o modelo aprende com dados gerais, possivelmente desatualizados, incompletos ou contraditórios, e não conhece as políticas internas do Bytebank. Perguntado sobre elas, ele "completa" com o que é provável em bancos em geral.
2. **Natureza probabilística da geração:** o LLM escolhe o próximo token mais provável, sem verificar se é verdade. Ele é otimizado para fluência, não para veracidade, e raramente diz "não sei" sem instrução explícita.
3. **Contexto e instruções insuficientes:** prompts vagos, falta de contexto recuperado, chunks fragmentados ou ambíguos e perguntas fora do escopo levam o modelo a preencher lacunas por conta própria.

### 2.2 Técnicas de mitigação adotadas

1. **RAG (Retrieval-Augmented Generation):** as respostas são ancoradas em trechos recuperados da base oficial de políticas, com citação de fonte.
2. **Prompt restritivo:** "Responda somente com base no contexto. Se não encontrar, diga que não encontrou." Temperatura 0 para respostas factuais.
3. **Curadoria da base:** políticas revisadas, sem duplicidades nem contradições, com chunking que preserva o sentido e metadados de domínio e nível de acesso.
4. **Verificação e Human-in-the-Loop:** checagem automática de valores (taxas, limites e prazos citados devem existir nos documentos-fonte). Encaminhamento a humano em temas de alto impacto (crédito, fraude, contestação).
5. **Avaliação contínua:** conjunto de perguntas com gabarito, avaliado por LLM como juiz a cada mudança de modelo, prompt ou base (ver `resultados/avaliacao.md`).

## 3. Os quatro pilares do LLM Ops no contexto bancário

| Pilar | Aplicação no Bytebank |
|---|---|
| **Gerenciamento** | Inventário de modelos, prompts e bases, com versão, dono e data de revisão. Catálogo de agentes (Agent Cards). Controle de acesso às chaves de API (armazenadas em cofre/`.env`, nunca no código). Registro de cada caso de uso e de sua aprovação pelo DPO. |
| **Otimização** | Escolha do modelo pelo custo-benefício (ex.: GPT-4o-mini ou Gemini Flash para respostas de política). Chunking e `k` ajustados por avaliação. Re-ranking só quando aumenta a precisão. Cache de perguntas frequentes. Monitoramento de custo por conversa e por agente. |
| **Automação** | Pipeline de CI/CD que reindexa a base vetorial quando uma política muda, roda a suíte de avaliação e só publica se a acurácia não cair. Reprocessamento agendado. Alertas automáticos de falha. |
| **Qualidade** | Métricas monitoradas: acurácia com gabarito, taxa de "não encontrei", taxa de encaminhamento a humano, satisfação do cliente e incidentes de alucinação. Revisão humana amostral de conversas. Testes de regressão antes de cada versão. Trilha de auditoria para o Banco Central e a ANPD. |
