# ADR-001: RAG para consulta de políticas internas do Bytebank

| Campo | Valor |
|---|---|
| **Status** | Aceito |
| **Data** | 2026-12 |
| **Decisores** | Engenharia de IA (R), Engenharia de Dados (C), DPO (C), Segurança da Informação (C), Liderança de Dados e IA (A) |
| **Revisão** | Trimestral, ou quando a avaliação ficar abaixo dos critérios da seção 7 |
| **Implementação** | [`src/rag_pipeline.py`](../../src/rag_pipeline.py), [`src/config.py`](../../src/config.py), [`src/avaliacao.py`](../../src/avaliacao.py) |

---

## 1. Contexto

O chatbot do Bytebank precisa responder perguntas sobre políticas de conta corrente, cartão de crédito, suporte, RH e segurança com precisão e citando a fonte.

**Características da base** (medidas no `politicas_bytebank.csv`):

| Característica | Valor | Implicação técnica |
|---|---|---|
| Número de trechos | 50 | Volume pequeno hoje, mas a arquitetura precisa escalar para milhares de documentos |
| Domínios | 5 (`conta_corrente`, `cartao_credito`, `suporte`, `rh`, `seguranca`) | Permite filtrar por domínio, de acordo com o agente |
| Tamanho dos trechos | 128 a 225 caracteres (19 a 38 palavras, média de 29) | Cada trecho cabe inteiro em um chunk e na janela do modelo de embeddings |
| Nível de acesso | 29 `publico`, 21 `interno` (42%) | O controle de acesso é requisito, não melhoria |
| Conteúdo | Valores, prazos e percentuais (R$9,90, 48 horas, 14% ao mês) | Erros numéricos são o principal risco de alucinação |
| Frequência de mudança | Alta (tarifas, limites, regras do Banco Central) | O conhecimento precisa ser atualizado sem retreinar |

**Requisitos:** (R1) atualização sem retreinamento; (R2) citação da fonte em toda resposta; (R3) trechos internos nunca chegam ao cliente; (R4) dados internos não saem do ambiente do banco; (R5) suporte a português; (R6) custo previsível.

---

## 2. Decisão

Adotar **RAG** com a seguinte configuração:

| Componente | Escolha | Parâmetros |
|---|---|---|
| Carregamento | 1 linha do CSV = 1 `Document` | `page_content=conteudo`; metadados `id`, `dominio`, `secao`, `nivel_acesso`, `origem` |
| Chunking | `RecursiveCharacterTextSplitter` | `chunk_size=500`, `chunk_overlap=100`, separadores `["\n\n", "\n", " ", ""]` |
| Enriquecimento | Categoria semântica por palavras-chave | 8 categorias, texto em `.lower()`, ordem de prioridade fixa |
| Embeddings | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | 384 dimensões, executado localmente |
| Vector store | ChromaDB persistente | Índice HNSW, `hnsw:space = cosine` |
| Recuperação | Similaridade de cosseno | `k=8` candidatos, filtro `nivel_acesso` antes da busca |
| Re-ranking | LLM com saída estruturada (Pydantic) | Nota de 0 a 10 por trecho em **uma** chamada; mantém o top 4 |
| Geração | GPT-4o-mini ou Gemini 2.5 Flash | `temperature=0`; responde só com o contexto; cita `[id: N]` |
| Saída | Resposta + `source_documents` | Metadados completos de cada fonte |

Fine-tuning fica fora do escopo como fonte de fatos.

---

## 3. (a) Por que RAG e não fine-tuning

### 3.1 Comparação

| Critério | RAG | Fine-tuning | Peso para o Bytebank |
|---|---|---|---|
| **Custo inicial** | Baixo: indexar 50 trechos leva segundos em CPU | Alto: montar milhares de pares pergunta-resposta, treinar e validar | Médio |
| **Custo por mudança de política** | Reindexar o trecho alterado | Novo ciclo de dados, treino, validação e deploy | **Alto** (R1) |
| **Tempo para refletir uma mudança** | Minutos | Dias a semanas | **Alto** (R1) |
| **Rastreabilidade** | Cada resposta aponta os trechos usados | O conhecimento fica nos pesos, sem fonte | **Alto** (R2) |
| **Controle de acesso** | Filtro por metadado no momento da busca | Inviável: o que foi treinado pode aparecer para qualquer usuário | **Crítico** (R3) |
| **Esquecer uma regra revogada** | Remover o trecho da base | Exige retreino, e a regra antiga pode persistir | Alto |
| **Alucinação** | Reduzida pela ancoragem (não eliminada) | Persiste, e o modelo pode "lembrar" errado com confiança | Alto |
| **Latência por consulta** | Maior: embedding, busca, re-ranking e geração | Menor: só a geração | Baixo (atendimento tolera 2 a 5 s) |
| **Tokens por consulta** | Maiores (contexto no prompt) | Menores | Médio (R6) |

### 3.2 Custo por consulta (ordem de grandeza)

| Etapa | Tokens de entrada | Tokens de saída |
|---|---|---|
| Re-ranking (8 trechos de ~60 tokens + instruções) | ~650 | ~80 |
| Geração (4 trechos + pergunta + instruções) | ~400 | ~120 |
| **Total RAG** | **~1.050** | **~200** |
| Sem RAG (só pergunta e instruções) | ~60 | ~150 |

O RAG custa cerca de 6 vezes mais tokens por consulta, mas, com um modelo da faixa do GPT-4o-mini, continua em frações de centavo por pergunta. O custo de uma resposta errada (reclamação, estorno, risco regulatório) é muito maior.

### 3.3 Quando o fine-tuning seria a melhor escolha

RAG não é sempre superior. O fine-tuning seria preferível para:
- **Classificar intenções** em alto volume (o supervisor do multiagente): tarefa estável e com rótulos, em que um modelo pequeno ajustado é mais barato e rápido que um LLM grande.
- **Tom de voz e formato** padronizados no atendimento.
- **Cenários sem tolerância a latência**, em que a busca vetorial não cabe no orçamento de tempo.

**Arquitetura futura possível:** fine-tuning para estilo e classificação, e RAG para fatos.

### 3.4 Alternativas descartadas

| Alternativa | Motivo da rejeição |
|---|---|
| Colocar todas as políticas no prompt (*long context*) | Funciona com 50 trechos (~3 mil tokens), mas não escala, custa mais por consulta, piora a precisão em contextos longos e não permite filtrar trechos internos |
| Busca só por palavra-chave (BM25) | Falha em paráfrases ("perdi meu cartão" x "perda ou roubo"); fica como complemento futuro em busca híbrida |
| Fine-tuning com os 50 trechos | Viola R1, R2 e R3 |

---

## 4. (b) Escolha do modelo de embeddings

### 4.1 Critérios e candidatos

| Modelo | Tipo | Dimensão | Janela (tokens) | Multilíngue | Dados saem do banco? | Custo |
|---|---|---|---|---|---|---|
| **`paraphrase-multilingual-MiniLM-L12-v2`** ✅ | Open source | **384** | **128** | Sim (50+ línguas) | **Não** | Sem custo por chamada |
| `intfloat/multilingual-e5-base` | Open source | 768 | 512 | Sim | Não | Sem custo por chamada |
| `BAAI/bge-m3` | Open source | 1.024 | 8.192 | Sim (100+ línguas) | Não | Sem custo por chamada, mas exige mais memória e GPU para volume alto |
| `text-embedding-3-small` (OpenAI) | Proprietário | 1.536 | 8.191 | Sim | **Sim** | Pago por token |
| `text-embedding-004` (Google) | Proprietário | 768 | 2.048 | Sim | **Sim** | Pago por token |

### 4.2 Análise de cada critério

**Janela de contexto.** O MiniLM trunca a entrada em 128 tokens. Os trechos atuais têm de 19 a 38 palavras, o que dá aproximadamente 30 a 80 tokens no tokenizador do modelo, então nenhum trecho é truncado. **Risco:** um chunk de 500 caracteres pode passar de 128 tokens, e o final do texto seria ignorado no embedding. **Controle:** se entrarem documentos longos, reduzir o `chunk_size` para ~350 caracteres ou migrar para o `multilingual-e5-base` (512 tokens).

**Dimensão do vetor.** Com 384 dimensões e `float32`, cada vetor ocupa 1,5 KB:

| Volume | 384 dim (MiniLM) | 768 dim (e5-base) | 1.536 dim (OpenAI) |
|---|---|---|---|
| 50 chunks (hoje) | 75 KB | 150 KB | 300 KB |
| 100 mil chunks | ~150 MB | ~300 MB | ~600 MB |
| 1 milhão de chunks | ~1,5 GB | ~3 GB | ~6 GB |

Dimensões menores significam buscas mais rápidas e índice menor. A perda de expressividade é aceitável para trechos curtos e de vocabulário controlado.

**Suporte multilíngue.** As perguntas e as políticas estão em português. Modelos treinados só em inglês (ex.: `all-MiniLM-L6-v2`) separam mal sinônimos em português ("anuidade" x "mensalidade do cartão"). Os candidatos da tabela foram todos treinados com dados multilíngues.

**Privacidade (critério eliminatório).** Com um modelo proprietário, cada trecho interno seria enviado à API na indexação, e cada pergunta de cliente, na consulta. Isso exige avaliação contratual e de transferência internacional de dados (LGPD, arts. 33 a 36). O modelo local elimina esse risco.

### 4.3 Decisão e plano de evolução

1. **Agora:** MiniLM multilíngue local, leve o bastante para rodar em CPU.
2. **Se o hit rate@4 ficar abaixo de 90%:** testar o `multilingual-e5-base` (com os prefixos `query:` e `passage:` que o modelo exige) e depois o `bge-m3`.
3. **Modelo proprietário:** só para comparação com dados fictícios (`EMBEDDINGS_PROVIDER=openai`) ou se houver contrato que atenda o DPO.
4. **Regra fixa:** o mesmo modelo na indexação e na consulta. Trocar o modelo exige reindexar tudo, pois vetores de modelos diferentes não são comparáveis.

---

## 5. Decisões de recuperação e geração

### 5.1 Chunking: 500 caracteres, recursivo, overlap de 100

- **Por que 500:** o maior trecho tem 225 caracteres, então cada política vira **um chunk inteiro** (50 trechos geram 50 chunks, conferido na execução). Uma regra nunca é partida.
- **Por que recursivo e não tamanho fixo:** se uma política longa entrar, o splitter corta primeiro em parágrafo, depois em linha e por último em palavra. O tamanho fixo cortaria no meio de uma frase ("no míni" / "mo 2 anos").
- **Por que não por frase:** muitas regras dependem de duas frases juntas (ex.: id 3, tarifa zero **e** limite de TEDs). Separar por frase perderia essa relação.
- **Por que overlap de 100 (20%):** não muda nada nos trechos atuais, mas em documentos longos garante que uma condição que atravessa a fronteira apareça inteira em pelo menos um chunk. Acima de ~25%, o overlap só duplicaria conteúdo e custo.

### 5.2 Métrica de similaridade: cosseno

O **padrão do ChromaDB é L2** (distância euclidiana). Configuramos `hnsw:space = cosine` porque o modelo foi treinado com similaridade de cosseno, e o cosseno compara a direção dos vetores (o significado) sem ser afetado pelo tamanho. Com vetores normalizados, as duas métricas ordenam os resultados da mesma forma, mas declarar o cosseno deixa a escolha explícita e evita erro se um modelo sem normalização for adotado.

### 5.3 Índice: HNSW (ANN)

O ChromaDB usa HNSW, um algoritmo de vizinhos aproximados. Com 50 vetores, a diferença para uma busca exata é irrelevante. Em milhões de chunks, o HNSW mantém a busca em milissegundos, com recall próximo de 100% nos parâmetros padrão.

### 5.4 k=8 na busca e top 4 após o re-ranking

- **k=8:** o filtro de acesso elimina 42% da base para o cliente, e a pergunta pode tocar dois domínios (ex.: "limite" aparece em Pix, cartão e empréstimo). Recuperar 8 dá margem para o re-ranking encontrar o trecho certo.
- **Top 4:** cobre perguntas que dependem de mais de um trecho (ex.: anuidade padrão no id 9 **e** desconto no id 10) sem encher o prompt de ruído. Mais contexto irrelevante aumenta o risco de o LLM misturar valores.

### 5.5 Re-ranking: LLM em vez de cross-encoder

| Opção | Precisão | Latência | Custo | Dados saem do banco? |
|---|---|---|---|---|
| Sem re-ranking | Base | Menor | Nenhum | Não |
| **LLM com saída estruturada** ✅ | Alta, entende nuances de negócio | +1 chamada (~1 s) | ~730 tokens por consulta | Sim, se o LLM for externo |
| Cross-encoder local (ex.: `BAAI/bge-reranker-v2-m3`) | Alta | ~100 a 300 ms em CPU | Sem custo por chamada | Não |

**Decisão para o protótipo:** LLM, porque reaproveita o modelo já configurado, a saída Pydantic garante notas válidas (0 a 10) e uma **única chamada** avalia os 8 trechos de uma vez. **Para produção:** migrar para o cross-encoder local, pelo mesmo critério de privacidade dos embeddings.

### 5.6 Geração: temperatura 0 e prompt restritivo

- `temperature=0`: respostas de política devem ser determinísticas e reprodutíveis.
- O prompt exige responder **somente** com o contexto, dizer "não encontrei" quando faltar informação e citar `[id: N]`, o que permite verificar automaticamente se os ids citados estão entre os recuperados.

---

## 6. (c) Estratégia de metadados dos chunks

### 6.1 Esquema

| Metadado | Tipo | Origem | Exemplo | Uso na recuperação |
|---|---|---|---|---|
| `origem` | string | Nome do arquivo | `politicas_bytebank.csv` | Reindexação seletiva: ao atualizar um arquivo, apagar só os chunks dele |
| `id` | int | Coluna `id` | `9` | Citação na resposta, auditoria e cálculo do hit rate na avaliação |
| `chunk_id` | int | Gerado no split | `8` | Distingue chunks do mesmo documento quando um documento longo é dividido |
| `dominio` | string | Coluna `dominio` | `cartao_credito` | **Filtro por agente:** o agente de cartão busca só em `cartao_credito` |
| `secao` | string | Coluna `secao` | `anuidade` | Desambigua seções parecidas e mede a cobertura da base |
| `categoria` | string | Palavras-chave | `seguranca` | Agrupamento transversal (ex.: o trecho de MFA em `rh` também é `seguranca`) |
| `nivel_acesso` | string | Coluna `nivel_acesso` | `publico` | **Controle de acesso** antes da busca |

### 6.2 Filtros por canal

```python
# Chatbot de clientes: só trechos públicos
retriever = criar_retriever(vs, k=8, niveis_permitidos=["publico"])
# → search_kwargs = {"k": 8, "filter": {"nivel_acesso": {"$in": ["publico"]}}}

# Agente especializado de cartão (evolução): domínio + nível de acesso
filtro = {"$and": [{"dominio": "cartao_credito"}, {"nivel_acesso": {"$in": ["publico"]}}]}

# Assistente interno de atendentes: público + interno
retriever = criar_retriever(vs, k=8, niveis_permitidos=["publico", "interno"])
```

### 6.3 Por que filtrar antes e não depois

| Estratégia | Problema |
|---|---|
| Filtrar a resposta depois de gerada | O LLM já leu o trecho interno e pode tê-lo usado na resposta |
| Filtrar os chunks depois da busca (pós-filtro) | Se 5 dos 8 recuperados forem internos, sobram 3, menos do que o top 4 |
| **Filtrar na busca (pré-filtro)** ✅ | O espaço de busca já exclui os trechos proibidos, e o k é preenchido só com trechos permitidos |

### 6.4 Categoria semântica: cuidados

A categoria é atribuída por regras de palavras-chave, em ordem de prioridade (`suporte` → `seguranca` → `rh` → `cartao` → `abertura` → `credito_investimentos` → `tarifas` → `pix`), sobre o texto em `.lower()`. Os testes mostraram um falso positivo: "legi**sla**ção" foi classificada como `suporte` pela regra "sla". A regra foi trocada por termos específicos ("prioridade", " sla "). Por isso a categoria é usada para **análise e agrupamento**, não como filtro rígido de segurança. O filtro de segurança usa apenas `nivel_acesso`, que vem da fonte.

---

## 7. Critérios de aceite e monitoramento

| Métrica | Como medir | Meta |
|---|---|---|
| Acurácia com RAG | LLM como juiz contra o gabarito (`src/avaliacao.py`) | ≥ 90% |
| Ganho sobre o modelo sem RAG | Diferença de acurácia entre com e sem RAG | Positivo em todas as perguntas sobre valores e prazos |
| Hit rate@4 | Trecho esperado entre os 4 usados | ≥ 90% |
| Vazamento de trecho interno | Respostas do canal cliente que citam ids `interno` | 0 |
| Latência p95 | Tempo da pergunta à resposta | ≤ 5 s |

Se a acurácia cair, o hit rate separa a causa: **hit rate baixo** indica problema de recuperação (chunking, embeddings, k), e **hit rate alto com acurácia baixa** indica problema de geração (prompt, modelo).

---

## 8. Consequências

**Positivas:** políticas atualizadas em minutos, resposta com fonte auditável, controle de acesso por canal, dados internos dentro do banco e custo previsível.

**Negativas:** latência e tokens maiores que um LLM sem RAG, dependência da qualidade da base (curadoria contínua), limite de 128 tokens do modelo de embeddings para documentos longos e re-ranking por LLM externo no protótipo.

**Riscos e mitigação:**

| Risco | Mitigação |
|---|---|
| Recuperar um trecho parecido mas errado (ex.: limite do cartão em vez do limite do Pix) | Re-ranking, top 4 e citação obrigatória de id |
| Política desatualizada na base | Dono por domínio, revisão periódica e reindexação automática a cada mudança no arquivo |
| Truncamento de chunks longos no embedding | Monitorar o tamanho em tokens na ingestão e ajustar o `chunk_size` ou o modelo |
| Prompt injection dentro de um documento | Só documentos curados entram na base e o prompt delimita contexto e instruções |
