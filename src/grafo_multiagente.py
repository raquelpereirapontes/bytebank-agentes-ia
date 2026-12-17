"""Protótipo do grafo multiagente do Bytebank (etapa 4.3).

Supervisor classifica a intenção -> aresta condicional -> agente
especializado (simulado) -> nó de síntese.

Uso:
    python src/grafo_multiagente.py
"""
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from config import get_llm

Dominio = Literal["conta_corrente", "cartao_credito", "suporte"]


class AgentState(TypedDict):
    mensagem: str
    classificacao: str
    resposta_agente: str
    resposta_final: str


class Classificacao(BaseModel):
    dominio: Dominio = Field(description="Domínio da mensagem do cliente")


PROMPT_CLASSIFICACAO = (
    "Classifique a mensagem do cliente do Bytebank em UM domínio:\n"
    "- conta_corrente: abertura, encerramento, tarifas, TED, Pix, empréstimo, investimentos, portabilidade\n"
    "- cartao_credito: cartões Silver/Gold/Platinum, anuidade, limite, fatura, pontos, compras internacionais\n"
    "- suporte: canais de atendimento, reclamações, ouvidoria, fraude, bloqueio, senhas, dados pessoais\n\n"
    "Mensagem: {mensagem}"
)

PALAVRAS = {
    "cartao_credito": ["cartão", "cartao", "anuidade", "fatura", "platinum", "gold", "silver", "pontos", "limite do cartão"],
    "suporte": ["reclama", "ouvidoria", "atendimento", "fraude", "golpe", "senha", "bloque", "contest", "suporte"],
    "conta_corrente": ["conta", "pix", "ted", "tarifa", "empréstimo", "investimento", "portabilidade", "saldo"],
}


def classificar_por_palavras(mensagem: str) -> str:
    """Fallback sem LLM (modo offline)."""
    texto = mensagem.lower()
    for dominio, palavras in PALAVRAS.items():
        if any(p in texto for p in palavras):
            return dominio
    return "suporte"


# ------------------------------------------------------------------- nós
def classificar(state: AgentState) -> dict:
    llm = get_llm()
    if llm is None:
        return {"classificacao": classificar_por_palavras(state["mensagem"])}
    resultado = llm.with_structured_output(Classificacao).invoke(
        PROMPT_CLASSIFICACAO.format(mensagem=state["mensagem"])
    )
    return {"classificacao": resultado.dominio}


def agente_conta_corrente(state: AgentState) -> dict:
    return {"resposta_agente": (
        "A conta digital não tem tarifa de manutenção, o Pix é ilimitado e gratuito "
        "e há 5 TEDs gratuitas por mês (R$9,90 cada adicional)."
    )}


def agente_cartao_credito(state: AgentState) -> dict:
    return {"resposta_agente": (
        "Temos os cartões Silver (sem anuidade), Gold (R$29,90/mês, isento acima de R$2.000 em gastos) "
        "e Platinum (R$59,90/mês, isento acima de R$5.000). A aprovação depende de análise de crédito."
    )}


def agente_suporte(state: AgentState) -> dict:
    return {"resposta_agente": (
        "Você pode falar conosco pelo chat do aplicativo (24h), pelo 0800-123-4567 (seg a sex, 8h-20h) "
        "ou por suporte@bytebank.com.br. Transações não reconhecidas devem ser contestadas em até 48 horas."
    )}


NOMES = {
    "conta_corrente": "Conta Corrente",
    "cartao_credito": "Cartão de Crédito",
    "suporte": "Suporte",
}


def sintetizar(state: AgentState) -> dict:
    return {"resposta_final": (
        f"[Agente: {NOMES[state['classificacao']]}]\n{state['resposta_agente']}\n\n"
        "Posso ajudar em mais alguma coisa?"
    )}


def rotear(state: AgentState) -> str:
    """Aresta condicional: retorna exatamente o nome do nó de destino."""
    return state["classificacao"]


# ----------------------------------------------------------------- grafo
def construir_grafo():
    grafo = StateGraph(AgentState)
    grafo.add_node("classificar", classificar)
    grafo.add_node("conta_corrente", agente_conta_corrente)
    grafo.add_node("cartao_credito", agente_cartao_credito)
    grafo.add_node("suporte", agente_suporte)
    grafo.add_node("sintetizar", sintetizar)

    grafo.add_edge(START, "classificar")
    grafo.add_conditional_edges(
        "classificar",
        rotear,
        {"conta_corrente": "conta_corrente", "cartao_credito": "cartao_credito", "suporte": "suporte"},
    )
    for agente in ("conta_corrente", "cartao_credito", "suporte"):
        grafo.add_edge(agente, "sintetizar")
    grafo.add_edge("sintetizar", END)
    return grafo.compile()


app = construir_grafo()


def perguntar(mensagem: str) -> AgentState:
    return app.invoke({"mensagem": mensagem, "classificacao": "", "resposta_agente": "", "resposta_final": ""})


if __name__ == "__main__":
    print("=== Grafo em Mermaid ===")
    print(app.get_graph().draw_mermaid())

    testes = [
        "Quanto custa fazer uma TED na conta digital?",
        "Qual a anuidade do cartão Platinum?",
        "Vi uma compra que não reconheço, o que faço?",
    ]
    for t in testes:
        estado = perguntar(t)
        print(f"\nPergunta: {t}\nClassificação: {estado['classificacao']}\n{estado['resposta_final']}")
