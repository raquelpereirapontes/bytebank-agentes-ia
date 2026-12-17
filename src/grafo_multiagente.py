"""Protótipo do grafo multiagente do Bytebank (etapa 4.3).

Fluxo
-----
    START
      │
      ▼
    classificar ──(aresta condicional: rotear)──┬──► conta_corrente ──┐
                                                ├──► cartao_credito ──┼──► sintetizar ──► END
                                                └──► suporte ─────────┘

1. ``classificar``: o supervisor decide o domínio da mensagem.
   - Com LLM: saída estruturada (Pydantic) com domínio, confiança e motivo,
     guiada por definições de cada domínio, regras de desempate e exemplos
     (few-shot).
   - Sem LLM (modo offline) ou se o LLM falhar: regras de palavras-chave com
     pontuação por domínio.
   - Se a confiança for baixa ou o domínio vier inválido, a mensagem vai para
     ``suporte``, o agente generalista que pode transferir o atendimento.
2. ``rotear``: função da aresta condicional. Lê ``classificacao`` do estado e
   devolve exatamente o nome do nó de destino (tabela ``ROTAS``).
3. Agentes especializados: simulados, com respostas fixas por domínio.
4. ``sintetizar``: formata a resposta final, identificando o agente.

Uso:
    python src/grafo_multiagente.py
"""
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from config import get_llm

# --------------------------------------------------------------------------
# Estado compartilhado entre os nós
# --------------------------------------------------------------------------
Dominio = Literal["conta_corrente", "cartao_credito", "suporte"]
DOMINIOS: tuple[str, ...] = ("conta_corrente", "cartao_credito", "suporte")
DOMINIO_PADRAO = "suporte"      # destino seguro quando a intenção não é clara
LIMIAR_CONFIANCA = 0.6          # abaixo disso, encaminha ao agente generalista


class AgentState(TypedDict):
    mensagem: str               # pergunta original do cliente
    classificacao: str          # domínio escolhido pelo supervisor (= nome do nó de destino)
    resposta_agente: str        # resposta bruta do agente especializado
    resposta_final: str         # resposta formatada entregue ao cliente
    # Campos de rastreabilidade da decisão de roteamento (auditoria e depuração)
    confianca: float            # 0 a 1
    motivo_classificacao: str   # justificativa curta da escolha
    metodo_classificacao: str   # "llm", "palavras_chave" ou "fallback"


# --------------------------------------------------------------------------
# Classificação com LLM
# --------------------------------------------------------------------------
class Classificacao(BaseModel):
    """Saída estruturada exigida do LLM: impede respostas fora dos 3 domínios."""

    dominio: Dominio = Field(description="Domínio da mensagem do cliente")
    confianca: float = Field(ge=0, le=1, description="Confiança na classificação, de 0 a 1")
    motivo: str = Field(description="Uma frase explicando a escolha")


PROMPT_CLASSIFICACAO = """Você é o supervisor do atendimento do Bytebank. Classifique a mensagem do cliente em UM domínio.

## Domínios
- conta_corrente: abertura e encerramento de conta, tarifas, TED, Pix (chaves e limites), empréstimo pessoal, investimentos (CDB, LCI, fundos), portabilidade de salário.
- cartao_credito: cartões Silver, Gold e Platinum, solicitação, anuidade, limite do cartão, fatura e pagamento mínimo, programa de pontos, compras internacionais, seguro viagem.
- suporte: canais de atendimento, reclamações e ouvidoria, fraude e transações não reconhecidas, contestação, bloqueio de conta, senhas e acesso ao aplicativo, LGPD e dados pessoais.

## Regras de desempate
1. Fraude, golpe, transação não reconhecida ou contestação → suporte, mesmo que envolva o cartão ou o Pix (é caso de segurança).
2. "Limite" do cartão → cartao_credito; "limite" do Pix ou de empréstimo → conta_corrente.
3. Perda ou roubo do cartão (bloqueio do cartão) → cartao_credito.
4. Se houver duas intenções, escolha a principal (a primeira pedida) e reduza a confiança.
5. Se a mensagem não tiver relação clara com nenhum domínio, use suporte com confiança baixa.

## Exemplos
- "Quanto custa uma TED?" → conta_corrente (confiança 0.95)
- "Meu Pix noturno está limitado a mil reais" → conta_corrente (0.9)
- "Qual a anuidade do Gold?" → cartao_credito (0.95)
- "Perdi meu cartão" → cartao_credito (0.85)
- "Apareceu uma compra no cartão que não fiz" → suporte (0.9)
- "Quero falar com a ouvidoria" → suporte (0.95)
- "Oi, tudo bem?" → suporte (0.3)

Mensagem: {mensagem}"""


def classificar_com_llm(mensagem: str, llm) -> Classificacao:
    return llm.with_structured_output(Classificacao).invoke(PROMPT_CLASSIFICACAO.format(mensagem=mensagem))


# --------------------------------------------------------------------------
# Classificação por palavras-chave (modo offline e fallback)
# --------------------------------------------------------------------------
# Cada domínio tem termos com peso. A pontuação é a soma dos pesos encontrados.
# Termos de fraude têm peso alto para vencer palavras como "cartão" ou "Pix"
# (mesma regra de desempate 1 do prompt).
PALAVRAS_CHAVE: dict[str, dict[str, int]] = {
    "suporte": {
        "fraude": 8, "golpe": 8, "não reconheço": 8, "nao reconheco": 8, "não fiz": 8,
        "contest": 8, "reclama": 3, "ouvidoria": 3, "atendimento": 2, "senha": 2,
        "bloqueada": 2, "lgpd": 3, "dados pessoais": 3, "suporte": 2,
    },
    "cartao_credito": {
        "cartão": 2, "cartao": 2, "anuidade": 3, "fatura": 3, "platinum": 3, "gold": 3,
        "silver": 3, "pontos": 2, "internacional": 2, "perdi meu cartão": 4,
    },
    "conta_corrente": {
        "conta": 1, "pix": 3, "ted": 3, "tarifa": 2, "empréstimo": 3, "emprestimo": 3,
        "investimento": 3, "cdb": 3, "portabilidade": 3, "saldo": 2, "abrir": 2,
    },
}


def pontuar(mensagem: str) -> dict[str, int]:
    texto = mensagem.lower()
    return {
        dominio: sum(peso for termo, peso in termos.items() if termo in texto)
        for dominio, termos in PALAVRAS_CHAVE.items()
    }


def classificar_por_palavras(mensagem: str) -> Classificacao:
    pontos = pontuar(mensagem)
    total = sum(pontos.values())
    if total == 0:
        return Classificacao(dominio=DOMINIO_PADRAO, confianca=0.0, motivo="Nenhuma palavra-chave encontrada")
    dominio = max(pontos, key=pontos.get)
    return Classificacao(
        dominio=dominio,
        confianca=round(pontos[dominio] / total, 2),
        motivo=f"Pontuação por palavras-chave: {pontos}",
    )


# --------------------------------------------------------------------------
# Nós do grafo
# --------------------------------------------------------------------------
def classificar(state: AgentState) -> dict:
    """Nó supervisor: decide o domínio e registra como decidiu."""
    mensagem = state["mensagem"]
    llm = get_llm()
    metodo = "llm"
    try:
        resultado = classificar_com_llm(mensagem, llm) if llm else None
    except Exception as erro:  # falha de API não pode derrubar o atendimento
        resultado, metodo = None, f"palavras_chave (LLM falhou: {type(erro).__name__})"
    if resultado is None:
        resultado = classificar_por_palavras(mensagem)
        metodo = metodo if metodo != "llm" else "palavras_chave"

    dominio = resultado.dominio
    motivo = resultado.motivo
    # Guarda de segurança: domínio inválido ou confiança baixa → agente generalista.
    if dominio not in DOMINIOS or resultado.confianca < LIMIAR_CONFIANCA:
        motivo = f"Confiança {resultado.confianca} abaixo de {LIMIAR_CONFIANCA}; encaminhado ao suporte. ({motivo})"
        dominio, metodo = DOMINIO_PADRAO, f"fallback ({metodo})"

    return {
        "classificacao": dominio,
        "confianca": resultado.confianca,
        "motivo_classificacao": motivo,
        "metodo_classificacao": metodo,
    }


def agente_conta_corrente(state: AgentState) -> dict:
    return {"resposta_agente": (
        "A conta digital não tem tarifa de manutenção, o Pix é ilimitado e gratuito "
        "e há 5 TEDs gratuitas por mês (R$9,90 cada adicional). No período noturno "
        "(20h às 6h), o Pix é limitado a R$1.000 por transação."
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


NOMES = {"conta_corrente": "Conta Corrente", "cartao_credito": "Cartão de Crédito", "suporte": "Suporte"}


def sintetizar(state: AgentState) -> dict:
    return {"resposta_final": (
        f"[Agente: {NOMES[state['classificacao']]}]\n{state['resposta_agente']}\n\n"
        "Posso ajudar em mais alguma coisa?"
    )}


# --------------------------------------------------------------------------
# Roteamento
# --------------------------------------------------------------------------
# Tabela explícita: valor de "classificacao" → nome do nó de destino.
# Para adicionar um agente: crie o nó, inclua o domínio em DOMINIOS, no prompt
# e nesta tabela.
ROTAS: dict[str, str] = {
    "conta_corrente": "conta_corrente",
    "cartao_credito": "cartao_credito",
    "suporte": "suporte",
}


def rotear(state: AgentState) -> str:
    """Função da aresta condicional. Retorna EXATAMENTE o nome do nó de destino.
    Qualquer valor inesperado cai no agente padrão, para o grafo nunca quebrar."""
    return ROTAS.get(state["classificacao"], ROTAS[DOMINIO_PADRAO])


# --------------------------------------------------------------------------
# Montagem do grafo
# --------------------------------------------------------------------------
def construir_grafo():
    grafo = StateGraph(AgentState)
    grafo.add_node("classificar", classificar)
    grafo.add_node("conta_corrente", agente_conta_corrente)
    grafo.add_node("cartao_credito", agente_cartao_credito)
    grafo.add_node("suporte", agente_suporte)
    grafo.add_node("sintetizar", sintetizar)

    grafo.add_edge(START, "classificar")
    grafo.add_conditional_edges("classificar", rotear, ROTAS)  # o 3º argumento declara os destinos possíveis
    for agente in ROTAS.values():
        grafo.add_edge(agente, "sintetizar")
    grafo.add_edge("sintetizar", END)
    return grafo.compile()


app = construir_grafo()


def perguntar(mensagem: str) -> AgentState:
    estado_inicial: AgentState = {
        "mensagem": mensagem, "classificacao": "", "resposta_agente": "", "resposta_final": "",
        "confianca": 0.0, "motivo_classificacao": "", "metodo_classificacao": "",
    }
    return app.invoke(estado_inicial)


if __name__ == "__main__":
    print("=== Grafo em Mermaid ===")
    print(app.get_graph().draw_mermaid())

    testes = [
        "Quanto custa fazer uma TED na conta digital?",       # conta_corrente
        "Qual a anuidade do cartão Platinum?",                # cartao_credito
        "Vi uma compra que não reconheço, o que faço?",       # suporte
        "Apareceu um Pix que não fiz na minha conta",         # desempate: fraude vence Pix → suporte
        "Bom dia!",                                           # sem intenção clara → fallback suporte
    ]
    for t in testes:
        e = perguntar(t)
        print(f"\nPergunta: {t}")
        print(f"Rota: {e['classificacao']} | confiança: {e['confianca']} | método: {e['metodo_classificacao']}")
        print(f"Motivo: {e['motivo_classificacao']}")
        print(e["resposta_final"])
