"""Componentes para teste de fumaça sem chave de API e sem internet.

Servem apenas para verificar que o pipeline roda de ponta a ponta
(carregamento, chunking, metadados, Chroma, retriever, grafo). A qualidade
da recuperação NÃO é representativa: use embeddings reais para avaliar.
"""
import hashlib
import math
import re
import unicodedata

from langchain_core.embeddings import Embeddings

DIM = 512
STOPWORDS = set(
    "a o os as de do da dos das e em no na nos nas um uma para por com que se ao aos "
    "é ou qual quais como quanto quantos meu minha seu sua pelo pela são há até".split()
)


def normalizar(texto: str) -> list[str]:
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return [t for t in re.findall(r"[a-z0-9]+", texto) if t not in STOPWORDS]


class BagOfWordsEmbeddings(Embeddings):
    """Vetor de contagem de palavras (hashing trick), normalizado."""

    def _embed(self, texto: str) -> list[float]:
        vetor = [0.0] * DIM
        for token in normalizar(texto):
            radical = token[:6]  # radical simples: "cartao"/"cartoes", "anuidade"/"anuidades"
            indice = int(hashlib.md5(radical.encode()).hexdigest(), 16) % DIM
            vetor[indice] += 1.0
        norma = math.sqrt(sum(v * v for v in vetor)) or 1.0
        return [v / norma for v in vetor]

    def embed_documents(self, texts):
        return [self._embed(t) for t in texts]

    def embed_query(self, text):
        return self._embed(text)
