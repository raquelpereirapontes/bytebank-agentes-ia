# Olá, eu sou a Raquel Pontes 👋

**Economista, cientista de dados e professora** · Porto Alegre, RS

## Sobre mim

Sou economista e econometrista, doutora em Economia Aplicada pela UFV, com pós-doutorado em Economia na UFRGS/Itaú. Trabalho como cientista de dados especialista no SENAI-RS, sou professora na Escola de Gestão e Negócios da Unisinos e atuo como consultora.

Meu trabalho fica entre o rigor da econometria e a prática da inteligência artificial: transformar dados em decisões que possam ser explicadas, auditadas e confiáveis. Hoje me dedico a agentes de IA, RAG e governança de IA, com foco em aplicações responsáveis em setores regulados.

**Áreas:** ciência de dados · econometria · IA generativa · RAG e agentes · governança de IA · ensino

## Projetos em destaque

### 1. Bytebank: ecossistema de agentes de IA para atendimento bancário

**Motivação.** Em um banco digital, uma resposta errada de um chatbot não é só um erro de texto: uma taxa ou um prazo inventado vira promessa ao cliente e risco regulatório. Eu queria mostrar que dá para usar IA generativa em atendimento bancário com precisão e rastreabilidade.

**Problema resolvido.** As políticas do banco (contas, cartões, suporte, segurança) estavam dispersas e eram respondidas de forma inconsistente. Construí um assistente que:
- responde com base nas políticas oficiais, citando a fonte de cada resposta (RAG com ChromaDB e re-ranking);
- separa informação pública de interna por metadados, de modo que o cliente nunca vê critérios internos de crédito;
- encaminha cada pergunta ao agente especialista certo (LangGraph) e para em decisões de alto impacto, como a aprovação de um cartão Platinum, para revisão humana.

**Desafios técnicos.**
- Escolher entre RAG e fine-tuning com trade-offs reais de custo, atualização e controle de acesso, registrados em um ADR.
- Usar embeddings open source locais, porque dados bancários não devem sair do ambiente do banco.
- Medir a qualidade com LLM como juiz, comparando respostas com e sem RAG e verificando se a fonte correta foi recuperada.
- Desenhar a comunicação entre agentes (A2A) e com os sistemas (MCP), com pontos de Human-in-the-Loop e snapshots para auditoria.

**Tecnologias:** Python · LangChain · LangGraph · ChromaDB · Sentence Transformers · GPT-4o-mini/Gemini · Gradio · Mermaid

🔗 [Repositório do projeto](https://github.com/SEU-USUARIO/bytebank-agentes-ia)

<!-- Adicione aqui outros projetos (ex.: pesquisas em econometria, projetos de dados no SENAI-RS) -->

## Contato

- 📧 E-mail: seu.email@exemplo.com
- 💼 LinkedIn: [linkedin.com/in/SEU-PERFIL](https://www.linkedin.com/in/SEU-PERFIL)
- 🐙 GitHub: [github.com/SEU-USUARIO](https://github.com/SEU-USUARIO)

---

### Como publicar esta página
1. Crie um repositório **público** com o nome exatamente igual ao seu usuário (`SEU-USUARIO`) e coloque este arquivo como `README.md`. Ele aparece no seu perfil do GitHub.
2. Para o GitHub Pages: em *Settings → Pages*, escolha *Deploy from a branch*, branch `main`, pasta `/ (root)`. Para que a página fique em `https://SEU-USUARIO.github.io`, o repositório deve se chamar `SEU-USUARIO.github.io`. O README é renderizado como página inicial.
