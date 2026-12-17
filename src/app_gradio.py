"""Interface mínima em Gradio para o grafo multiagente (etapa 4.4).

Uso:
    python src/app_gradio.py   # abre em http://127.0.0.1:7860
"""
import gradio as gr

from grafo_multiagente import perguntar


def atender(mensagem: str):
    if not mensagem.strip():
        return "", "", "Digite uma pergunta."
    e = perguntar(mensagem)
    detalhes = f"Confiança: {e['confianca']} · Método: {e['metodo_classificacao']}\nMotivo: {e['motivo_classificacao']}"
    return e["classificacao"], detalhes, e["resposta_final"]


demo = gr.Interface(
    fn=atender,
    inputs=gr.Textbox(label="Sua pergunta", placeholder="Ex.: Qual a anuidade do cartão Gold?"),
    outputs=[
        gr.Textbox(label="Intenção detectada (agente)"),
        gr.Textbox(label="Detalhes do roteamento", lines=3),
        gr.Textbox(label="Resposta", lines=6),
    ],
    title="Bytebank | Assistente multiagente",
    description="O supervisor classifica sua pergunta e a encaminha ao agente especializado.",
    examples=[
        ["Quanto custa uma TED?"],
        ["Como aumento o limite do meu cartão?"],
        ["Quero registrar uma reclamação"],
    ],
    flagging_mode="never",
)

if __name__ == "__main__":
    demo.launch()
