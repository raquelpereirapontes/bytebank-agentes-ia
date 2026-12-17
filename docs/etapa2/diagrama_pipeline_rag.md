# Diagrama da pipeline RAG do Bytebank

```mermaid
flowchart TD
    subgraph INGESTAO["Ingestão (offline, a cada atualização da base)"]
        A[("a. Fonte de dados<br/>politicas_bytebank.csv<br/>50 trechos · 5 domínios")]
        B["b. Carregamento<br/>1 linha = 1 Document<br/>page_content = conteudo<br/>metadata = id, dominio, secao, nivel_acesso, origem"]
        C["c. Chunking<br/>RecursiveCharacterTextSplitter<br/>chunk_size=500 · separa por parágrafo → frase → palavra"]
        D["d. Overlap<br/>chunk_overlap=100<br/>preserva contexto entre chunks"]
        M["Enriquecimento de metadados<br/>categoria semântica por palavras-chave"]
        E["e. Embeddings<br/>paraphrase-multilingual-MiniLM-L12-v2<br/>open source · local · 384 dimensões"]
        F[("f. Vector store<br/>ChromaDB persistente<br/>coleção politicas_bytebank")]
        A --> B --> C --> D --> M --> E --> F
    end

    subgraph CONSULTA["Consulta (online, a cada pergunta)"]
        Q["Pergunta do cliente"]
        QE["Embedding da pergunta<br/>(mesmo modelo da ingestão)"]
        G["g. Retriever<br/>similaridade de cosseno · k=8<br/>filtro de metadados: nivel_acesso"]
        H["h. Re-ranking<br/>LLM atribui nota 0-10 a cada chunk<br/>mantém os 4 melhores"]
        I["i. Geração<br/>LLM (GPT-4o-mini / Gemini), temperatura 0<br/>responde só com base no contexto"]
        J["j. Resposta + source_documents<br/>ids, domínio e seção das fontes"]
        Q --> QE --> G --> H --> I --> J
    end

    F -. busca vetorial .-> G
    J --> K["Log de auditoria<br/>pergunta, versão da base, fontes, resposta"]
```

## Justificativas das escolhas

**c. Chunking:** `RecursiveCharacterTextSplitter` com 500 caracteres. Cada trecho do CSV tem entre 120 e 230 caracteres, então cada política vira um chunk inteiro, sem cortar frases. O separador recursivo tenta parágrafo, depois frase e depois palavra, de modo que, se políticas maiores forem adicionadas, os cortes respeitam a estrutura do texto. Tamanho fixo puro (ex.: 30 caracteres) cortaria regras ao meio.

**d. Overlap:** 100 caracteres (20%). Não tem efeito nos trechos curtos atuais, mas garante continuidade em documentos longos, quando uma regra começa em um chunk e termina no outro.

**e. Embeddings:** modelo **open source executado localmente**, porque as políticas incluem trechos `interno` (critérios de crédito, SLAs, segurança). Com um modelo proprietário via API, esses textos seriam enviados a um terceiro a cada indexação e consulta. O modelo escolhido é multilíngue (português) e leve. Alternativa avaliada: `text-embedding-3-small` (OpenAI), com qualidade maior, mas envio de dados para fora. Ver ADR-001.

**f. Vector store:**

| Critério | FAISS | ChromaDB | Supabase (pgvector) |
|---|---|---|---|
| Tipo | Biblioteca de busca em memória | Banco vetorial embarcado/servidor | Postgres gerenciado com extensão vetorial |
| Persistência | Manual (salvar/carregar índice) | Nativa | Nativa |
| Filtro por metadados | Não nativo | Nativo (`where`) | SQL completo |
| Infraestrutura | Nenhuma | Mínima | Serviço em nuvem |
| Escala | Muito alta (milhões de vetores) | Média | Alta |
| Dados sensíveis | Fica local | Fica local | Fica em nuvem de terceiro |

**Escolha: ChromaDB.** Tem persistência e filtro por metadados nativos (essencial para separar `publico` de `interno`), roda dentro da infraestrutura do banco e é simples para o volume atual. FAISS exigiria implementar o filtro, e o Supabase levaria os dados para a nuvem de terceiro. Em produção com milhões de documentos, a migração para pgvector em servidor próprio deve ser reavaliada.

**g. Retriever:** busca por similaridade de cosseno com `k=8` candidatos, para dar ao re-ranking margem de escolha.

**h. Re-ranking:** a busca vetorial é rápida mas aproximada. O LLM lê pergunta e trecho juntos e reordena por relevância real, e só os 4 melhores vão para o prompt, o que reduz ruído e custo.

**j. source_documents:** cada resposta devolve as fontes com metadados, para rastreabilidade, auditoria e explicabilidade.
