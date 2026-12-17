"""Configuração de provedores de LLM e embeddings.

As chaves ficam no arquivo .env (nunca no código). Variáveis usadas:
    LLM_PROVIDER        openai | gemini | offline       (padrão: openai)
    EMBEDDINGS_PROVIDER openai | gemini | hf | offline  (padrão: hf)
    OPENAI_API_KEY / GOOGLE_API_KEY
    LLM_MODEL           opcional (padrão: gpt-4o-mini ou gemini-2.5-flash)

O modo "offline" existe só para teste de fumaça (sem chave e sem internet):
embeddings por contagem de palavras e classificação por palavras-chave.
Não use o modo offline para medir qualidade.
"""
import os

from dotenv import load_dotenv

load_dotenv()

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "openai").lower()
EMBEDDINGS_PROVIDER = os.getenv("EMBEDDINGS_PROVIDER", "hf").lower()


def get_llm(temperature: float = 0.0):
    """Retorna o modelo de chat configurado, ou None no modo offline."""
    if LLM_PROVIDER == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=os.getenv("LLM_MODEL", "gpt-4o-mini"), temperature=temperature)
    if LLM_PROVIDER == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(model=os.getenv("LLM_MODEL", "gemini-2.5-flash"), temperature=temperature)
    return None


def get_embeddings():
    """Retorna o modelo de embeddings configurado."""
    if EMBEDDINGS_PROVIDER == "openai":
        from langchain_openai import OpenAIEmbeddings

        return OpenAIEmbeddings(model="text-embedding-3-small")
    if EMBEDDINGS_PROVIDER == "gemini":
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        return GoogleGenerativeAIEmbeddings(model="models/text-embedding-004")
    if EMBEDDINGS_PROVIDER == "hf":
        # Open source, multilíngue e executado localmente: os textos não saem do ambiente do banco.
        from langchain_huggingface import HuggingFaceEmbeddings

        return HuggingFaceEmbeddings(model_name="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
    from offline import BagOfWordsEmbeddings

    return BagOfWordsEmbeddings()
