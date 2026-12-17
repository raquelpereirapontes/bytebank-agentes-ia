"""Avaliação do pipeline RAG com LLM como juiz (etapa 3.4).

Para cada pergunta do gabarito, gera a resposta sem RAG e com RAG, e pede a
um LLM juiz que compare com a resposta esperada. Salva a tabela em
resultados/avaliacao.md.

Uso:
    python src/avaliacao.py
"""
from pathlib import Path

from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from config import get_llm
from rag_pipeline import RAIZ, preparar, responder_com_rag, responder_sem_rag

GABARITO = [
    ("Quais documentos são necessários para abrir uma conta corrente?",
     "Ser maior de 18 anos, CPF válido, comprovante de residência dos últimos 90 dias e documento de identidade com foto.", 1),
    ("Quantas TEDs gratuitas por mês a conta digital oferece e quanto custa a adicional?",
     "5 TEDs gratuitas por mês; cada adicional custa R$9,90.", 3),
    ("Qual o limite de Pix no período noturno?",
     "R$1.000 por transação entre 20h e 6h; o aumento pode ser pedido no aplicativo, com ativação em 24 horas.", 32),
    ("Qual a anuidade do cartão Gold e como isentá-la?",
     "R$29,90 mensais, isenta com gastos acima de R$2.000 no mês.", 9),
    ("Qual o limite máximo do cartão Platinum?", "R$80.000.", 11),
    ("Qual é o pagamento mínimo da fatura e o que acontece se não for pago?",
     "15% do total; o não pagamento gera juros de 14% ao mês e multa de 2% sobre o saldo devedor.", 46),
    ("Em quanto tempo devo contestar uma transação não reconhecida?",
     "Em até 48 horas pelo aplicativo; o estorno provisório ocorre em até 2 dias úteis.", 30),
    ("Qual o prazo para atender uma solicitação de exclusão de dados pessoais?",
     "Até 15 dias úteis, mantendo os dados exigidos por obrigação legal.", 28),
    ("Qual o SLA de um chamado de prioridade crítica?",
     "Até 4 horas (casos como fraude e bloqueio indevido).", 16),
    ("Quantos dias de home office por semana a política permite?",
     "Até 3 dias por semana para áreas administrativas e de tecnologia.", 18),
]


class Veredito(BaseModel):
    correto: bool = Field(description="True se a resposta contém a informação essencial do gabarito sem contradizê-lo")
    justificativa: str = Field(description="Uma frase explicando o veredito")


PROMPT_JUIZ = ChatPromptTemplate.from_messages([
    ("system", "Você é um avaliador rigoroso. Compare a resposta gerada com o gabarito. "
               "Considere correta apenas se os valores, prazos e condições essenciais coincidirem."),
    ("human", "Pergunta: {pergunta}\nGabarito: {gabarito}\nResposta gerada: {resposta}"),
])


def julgar(juiz, pergunta, gabarito, resposta) -> Veredito:
    texto = resposta.content if hasattr(resposta, "content") else str(resposta)
    return (PROMPT_JUIZ | juiz.with_structured_output(Veredito)).invoke(
        {"pergunta": pergunta, "gabarito": gabarito, "resposta": texto}
    )


def main():
    llm = get_llm()
    if llm is None:
        raise SystemExit("A avaliação exige um LLM. Configure LLM_PROVIDER e a chave no .env.")
    vs = preparar(recriar=False) if (RAIZ / "chroma_bytebank").exists() else preparar()
    linhas, acertos_sem, acertos_com, fonte_ok = [], 0, 0, 0
    for i, (pergunta, gabarito, id_esperado) in enumerate(GABARITO, 1):
        sem = responder_sem_rag(pergunta, llm)
        com = responder_com_rag(pergunta, vs, llm)
        v_sem = julgar(llm, pergunta, gabarito, sem)
        v_com = julgar(llm, pergunta, gabarito, com["resposta"])
        ids = [d.metadata["id"] for d in com["source_documents"]]
        acertos_sem += v_sem.correto
        acertos_com += v_com.correto
        fonte_ok += id_esperado in ids
        linhas.append(
            f"| {i} | {pergunta} | {'✅' if v_sem.correto else '❌'} | {'✅' if v_com.correto else '❌'} "
            f"| {id_esperado} | {ids} | {v_com.justificativa} |"
        )
        print(f"{i}: sem RAG={v_sem.correto} com RAG={v_com.correto} fontes={ids}")

    n = len(GABARITO)
    tabela = "\n".join([
        "# Avaliação do pipeline RAG (LLM como juiz)\n",
        "| # | Pergunta | Sem RAG | Com RAG | id esperado | ids recuperados | Justificativa (com RAG) |",
        "|---|---|---|---|---|---|---|",
        *linhas,
        "",
        f"**Acurácia sem RAG:** {acertos_sem}/{n} ({acertos_sem / n:.0%})  ",
        f"**Acurácia com RAG:** {acertos_com}/{n} ({acertos_com / n:.0%})  ",
        f"**Fonte correta entre as 4 recuperadas (hit rate@4):** {fonte_ok}/{n} ({fonte_ok / n:.0%})",
    ])
    saida = RAIZ / "resultados" / "avaliacao.md"
    saida.parent.mkdir(exist_ok=True)
    saida.write_text(tabela, encoding="utf-8")
    print(f"\nResultados salvos em {saida}")


if __name__ == "__main__":
    main()
