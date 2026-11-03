# 🚀 AutoRAG (Universal Drag-and-Drop RAG & Agent Platform)

**AutoRAG** é uma plataforma que democratiza o acesso a sistemas de *Retrieval-Augmented Generation* (RAG) e Agentes Autónomos. Permite a qualquer utilizador ou empresa carregar a sua documentação técnica/manuais em formato *drag-and-drop* e obter automaticamente um assistente inteligente pronto a integrar em qualquer aplicação ou website via widget JavaScript ou Webhooks.

---

## 🏛️ Arquitetura do Sistema

A solução está dividida em 3 camadas principais:

- **Frontend & Orquestração Web (C# - ASP.NET Core MVC)**:
  - Localização: `src/AutoRAG.Web`
  - Painel de controlo, autenticação, gestão de projetos, upload e geração do widget.
- **Camada de Domínio / Negócio (C# - Class Library)**:
  - Localização: `src/AutoRAG.Core`
  - Modelos partilhados, DTOs e cliente HTTP para comunicação com o motor de IA.
- **Motor RAG e Agentes (Python - FastAPI)**:
  - Localização: `src/AutoRAG.RagEngine`
  - Chunking adaptativo, embeddings, pesquisa híbrida (Vector + BM25 com RRF), re-ranking e chamadas a LLMs.

---

## 🛠️ Como Abrir no Visual Studio

Basta abrir o ficheiro [AutoRAG.sln](file:///c:/Users/rud2r/Documents/AutoRAG/AutoRAG.sln) diretamente no **Visual Studio 2022+**.

Para instalar as dependências é fazer no terminal na pasta AutoRAG.Web: libman restore
