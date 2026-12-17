# ADR-001: RAG para consulta de políticas internas do Bytebank

- **Status:** Aceito
- **Data:** 2026-12
- **Decisores:** Engenharia de IA, Engenharia de Dados, DPO, Liderança de Dados e IA

## Contexto

O chatbot do Bytebank precisa responder perguntas sobre políticas de conta corrente, cartão de crédito, suporte, RH e segurança com precisão, citando a fonte. As políticas mudam com frequência (tarifas, limites, regras do Banco Central), parte delas é de acesso `interno`, e um erro pode gerar promessa indevida ao cliente e risco regulatório. Duas abordagens foram avaliadas: **RAG** e **fine-tuning**.

## Decisão

Adotar **RAG** com ChromaDB, embeddings open source executados localmente, metadados por chunk e re-ranking com LLM. O fine-tuning fica reservado para ajustes de **estilo e formato**, se necessário no futuro, nunca como fonte de fatos.

## (a) RAG x fine-tuning

| Critério | RAG | Fine-tuning |
|---|---|---|
| **Custo inicial** | Baixo: indexar documentos | Médio a alto: preparar milhares de exemplos e treinar (GPU ou API de treino) |
| **Custo por mudança** | Reindexar o trecho alterado, em minutos | Novo ciclo de dados, treino e validação |
| **Atualização do conhecimento** | Imediata, basta atualizar a base | Defasada até o próximo treino; o conhecimento antigo pode persistir no modelo |
| **Rastreabilidade** | Alta: cada resposta cita os trechos usados | Baixa: o conhecimento fica nos pesos, sem fonte |
| **Controle de acesso** | Por metadado (`nivel_acesso`) no momento da busca | Impossível: o que foi treinado pode vazar para qualquer usuário |
| **Alucinação** | Reduzida pela ancoragem no contexto (não eliminada) | Continua presente, e o modelo pode "lembrar" errado com confiança |
| **Latência e custo por consulta** | Maiores: busca + prompt mais longo + re-ranking | Menores: prompt curto, sem busca |
| **Onde é melhor** | Fatos que mudam, documentos, respostas com fonte | Tom de voz, formato fixo, vocabulário especializado, tarefas de classificação estáveis |

**Trade-offs reconhecidos:** RAG não é sempre superior. Ele depende da qualidade da recuperação (um chunk ruim gera resposta ruim), aumenta latência e tokens e exige manter a base vetorial. O fine-tuning seria preferível para padronizar o tom do atendimento ou para uma tarefa estável de alto volume, como classificar intenções. Para o caso do Bytebank, as exigências de **atualização frequente, rastreabilidade e controle de acesso** pesam mais e tornam o RAG a escolha adequada. Uma combinação futura é possível: fine-tuning para estilo e RAG para fatos.

## (b) Critérios de escolha do modelo de embeddings

| Critério | Requisito do Bytebank | Modelo escolhido: `paraphrase-multilingual-MiniLM-L12-v2` | Alternativa: `text-embedding-3-small` (OpenAI) |
|---|---|---|---|
| **Janela de contexto** | Comportar um chunk inteiro (500 caracteres ≈ 120-150 tokens) | 128 tokens (adequado ao chunk; trechos maiores exigem chunks menores) | 8.191 tokens |
| **Dimensão do vetor** | Equilíbrio entre precisão e custo de armazenamento e busca | 384 (leve, busca rápida) | 1.536 (mais expressivo, mais armazenamento) |
| **Suporte multilíngue** | Português obrigatório | Sim, treinado em mais de 50 línguas | Sim |
| **Privacidade** | Trechos internos não podem sair do ambiente do banco | Executa localmente | Texto enviado à API externa |
| **Custo** | Previsível | Sem custo por chamada | Pago por token |

**Decisão:** o modelo open source local, pela privacidade e pelo custo. Se a avaliação mostrar recuperação insuficiente, os próximos candidatos são `multilingual-e5` ou `bge-m3` (open source, janela maior), antes de considerar um modelo proprietário. O mesmo modelo deve ser usado na indexação e na consulta.

> Observação: o código aceita `EMBEDDINGS_PROVIDER=openai` ou `gemini` para comparação em ambiente de testes com dados fictícios.

## (c) Estratégia de metadados dos chunks

| Metadado | Origem | Exemplo | Como melhora a recuperação |
|---|---|---|---|
| `origem` | Nome do arquivo-fonte | `politicas_bytebank.csv` | Rastreabilidade e reindexação seletiva quando o arquivo muda |
| `id` | Coluna `id` | `9` | Citação da fonte na resposta e auditoria |
| `dominio` | Coluna `dominio` | `cartao_credito` | Filtro pelo domínio do agente especializado: o agente de cartão só busca em `cartao_credito` |
| `secao` | Coluna `secao` | `anuidade` | Desambiguação entre seções parecidas (ex.: `limite` x `anuidade`) e relatório de cobertura |
| `categoria` | Palavras-chave no conteúdo | `cartao`, `seguranca`, `pix` | Agrupamento semântico transversal (ex.: tudo sobre segurança, mesmo que esteja em `rh`) |
| `nivel_acesso` | Coluna `nivel_acesso` | `publico` / `interno` | **Controle de acesso:** o chatbot de clientes filtra `{"nivel_acesso": {"$in": ["publico"]}}` e nunca recupera critérios internos de crédito |

Filtrar **antes** da busca por similaridade reduz o espaço de busca, evita que trechos de outro domínio "parecidos" ocupem o top-k e impede vazamento de informação interna.

## Consequências

- Positivas: atualização imediata das políticas, respostas com fonte, controle de acesso e baixo custo de manutenção.
- Negativas: latência maior (busca e re-ranking) e dependência da qualidade da base. Exige avaliação contínua e um dono para a curadoria.
- Ações: suíte de avaliação (`src/avaliacao.py`) executada a cada mudança e revisão trimestral do modelo de embeddings.
