"""Pipeline RAG do Bytebank: carregamento, chunking, metadados, ChromaDB,
retriever, re-ranking com LLM e geração de resposta com fontes.

Uso:
    python src/rag_pipeline.py            # indexa e roda os testes da etapa 3
"""
import shutil
from pathlib import Path

import pandas as pd
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pydantic import BaseModel, Field

from config import get_embeddings, get_llm

RAIZ = Path(__file__).resolve().parent.parent
CSV = RAIZ / "data" / "politicas_bytebank.csv"
CHROMA_DIR = RAIZ / "chroma_bytebank"
COLECAO = "politicas_bytebank"

# Categoria semântica por palavras-chave (texto normalizado com .lower()).
# A ordem importa: a primeira categoria com palavra encontrada vence.
CATEGORIAS = {
    "suporte": ["chamado", "ouvidoria", "suporte@", "reclamaç", "prioridade", " sla "],
    "seguranca": ["fraude", "senha", "token", "lgpd", "dados pessoais", "criptografia", "biométrica",
                  "incidente", "autenticação", "dpo", "mfa", "transações não reconhecidas"],
    "rh": ["colaborador", "férias", "home office", "conduta", "capacitação", "desligamento"],
    "cartao": ["cartão", "anuidade", "fatura", "platinum", "gold", "silver", "rewards"],
    "abertura": ["abrir", "abertura", "menores de 18", "portabilidade", "encerramento"],
    "credito_investimentos": ["investimento", "cdb", "empréstimo"],
    "tarifas": ["tarifa", "ted", "taxa", "iof", "juros"],
    "pix": ["pix"],
}


def categorizar(texto: str) -> str:
    texto = texto.lower()
    for categoria, palavras in CATEGORIAS.items():
        if any(p in texto for p in palavras):
            return categoria
    return "geral"


# ---------------------------------------------------------------- 1. carga
def carregar_documentos(caminho: Path = CSV) -> list[Document]:
    df = pd.read_csv(caminho)
    return [
        Document(
            page_content=linha.conteudo,
            metadata={
                "id": int(linha.id),
                "dominio": linha.dominio,
                "secao": linha.secao,
                "nivel_acesso": linha.nivel_acesso,
                "origem": caminho.name,
            },
        )
        for linha in df.itertuples()
    ]


def gerar_chunks(documentos: list[Document]) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=100)
    chunks = splitter.split_documents(documentos)
    for i, chunk in enumerate(chunks):
        chunk.metadata["categoria"] = categorizar(chunk.page_content)
        chunk.metadata["chunk_id"] = i
    return chunks


# ----------------------------------------------------- 2. embeddings + Chroma
def criar_vector_store(chunks: list[Document], recriar: bool = True) -> Chroma:
    if recriar and CHROMA_DIR.exists():
        shutil.rmtree(CHROMA_DIR)  # evita conflito com execuções anteriores
    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    return Chroma.from_documents(
        chunks,
        embedding=get_embeddings(),
        collection_name=COLECAO,
        persist_directory=str(CHROMA_DIR),
        collection_metadata={"hnsw:space": "cosine"},  # o padrão do Chroma é L2; ver ADR-001
    )


def criar_retriever(vector_store: Chroma, k: int = 4, niveis_permitidos: list[str] | None = None):
    """Retriever por similaridade. niveis_permitidos filtra pelo metadado
    nivel_acesso (ex.: ["publico"] para o chatbot de clientes)."""
    kwargs = {"k": k}
    if niveis_permitidos:
        kwargs["filter"] = {"nivel_acesso": {"$in": niveis_permitidos}}
    return vector_store.as_retriever(search_type="similarity", search_kwargs=kwargs)


def imprimir_fontes(documentos: list[Document]) -> None:
    for doc in documentos:
        m = doc.metadata
        print(f"  - id={m['id']} | {m['dominio']}/{m['secao']} | {m['nivel_acesso']} | categoria={m['categoria']}")
        print(f"    {doc.page_content[:110]}...")


# ------------------------------------------------------------ 3. re-ranking
class ScoreChunk(BaseModel):
    indice: int = Field(description="Índice do trecho, como aparece na lista")
    score: int = Field(ge=0, le=10, description="Relevância do trecho para a pergunta, de 0 a 10")


class Ranking(BaseModel):
    scores: list[ScoreChunk]


PROMPT_RERANK = ChatPromptTemplate.from_messages([
    ("system", "Você avalia a relevância de trechos de políticas do Bytebank para uma pergunta. "
               "Dê uma nota de 0 (irrelevante) a 10 (responde diretamente) para CADA trecho."),
    ("human", "Pergunta: {pergunta}\n\nTrechos:\n{trechos}"),
])


def reranquear(pergunta: str, documentos: list[Document], top_n: int = 4, llm=None) -> list[Document]:
    llm = llm or get_llm()
    if llm is None:  # modo offline: mantém a ordem da busca vetorial
        return documentos[:top_n]
    trechos = "\n".join(f"[{i}] {d.page_content}" for i, d in enumerate(documentos))
    ranking = (PROMPT_RERANK | llm.with_structured_output(Ranking)).invoke({"pergunta": pergunta, "trechos": trechos})
    notas = {s.indice: s.score for s in ranking.scores}
    for i, doc in enumerate(documentos):
        doc.metadata["score_rerank"] = notas.get(i, 0)
    return sorted(documentos, key=lambda d: d.metadata["score_rerank"], reverse=True)[:top_n]


# --------------------------------------------------------------- 4. geração
PROMPT_RAG = ChatPromptTemplate.from_messages([
    ("system", "Você é o assistente de políticas do Bytebank. Responda SOMENTE com base no contexto. "
               "Se a resposta não estiver no contexto, diga que não encontrou a informação nas políticas. "
               "Seja objetivo e cite os ids das fontes usadas no formato [id: N]."),
    ("human", "Contexto:\n{contexto}\n\nPergunta: {pergunta}"),
])


def responder_com_rag(pergunta: str, vector_store: Chroma, llm=None, niveis_permitidos=None) -> dict:
    """Recupera 8 chunks, re-ranqueia com o LLM, usa os 4 melhores e responde."""
    llm = llm or get_llm()
    candidatos = criar_retriever(vector_store, k=8, niveis_permitidos=niveis_permitidos).invoke(pergunta)
    melhores = reranquear(pergunta, candidatos, top_n=4, llm=llm)
    contexto = "\n".join(f"[id: {d.metadata['id']}] {d.page_content}" for d in melhores)
    if llm is None:
        resposta = "(modo offline: sem LLM) Contexto recuperado:\n" + contexto
    else:
        resposta = (PROMPT_RAG | llm).invoke({"contexto": contexto, "pergunta": pergunta}).content
    return {"resposta": resposta, "source_documents": melhores}


def responder_sem_rag(pergunta: str, llm=None) -> str:
    llm = llm or get_llm()
    if llm is None:
        return "(modo offline: sem LLM)"
    return llm.invoke(f"Responda sobre o banco digital Bytebank: {pergunta}").content


def preparar(recriar: bool = True) -> Chroma:
    documentos = carregar_documentos()
    chunks = gerar_chunks(documentos)
    print(f"{len(documentos)} documentos -> {len(chunks)} chunks")
    return criar_vector_store(chunks, recriar=recriar)


if __name__ == "__main__":
    vs = preparar()

    print("\n=== Etapa 3.2: retriever (similarity, k=4) ===")
    perguntas_teste = [
        "Quais documentos preciso para abrir uma conta corrente?",          # conta corrente
        "Qual é a anuidade do cartão Gold e como isentar?",                # cartão de crédito
        "Em quanto tempo o Bytebank exclui meus dados pessoais pela LGPD?",  # segurança/LGPD
    ]
    retriever = criar_retriever(vs, k=4)
    for p in perguntas_teste:
        print(f"\nPergunta: {p}")
        imprimir_fontes(retriever.invoke(p))

    print("\n=== Etapa 3.3: RAG com re-ranking x LLM sem RAG ===")
    p = "Qual o limite de Pix no período noturno e como aumentar?"
    print("Sem RAG:", responder_sem_rag(p))
    resultado = responder_com_rag(p, vs)
    print("Com RAG:", resultado["resposta"])
    imprimir_fontes(resultado["source_documents"])
