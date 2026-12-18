<p align="center">
  <img src="docs/images/autorag-logo.png" alt="AutoRAG Logo" width="460" />
</p>

# AutoRAG — Plug-and-Play RAG & Agent Platform

**AutoRAG** é uma plataforma *multi-tenant* de *Retrieval-Augmented Generation* (RAG) e Agentes Autónomos desenvolvida como Prova de Aptidão Profissional (PAP). Permite a utilizadores e equipas carregar documentos, configurar assistentes isolados por projeto e integrá-los em qualquer website através de uma única linha de `<script>` (`widget.js`), combinando pesquisa documental com execução de ações via **Webhooks** ou **Eventos JavaScript**.

---

## Principais Funcionalidades

- **Hierarquia Multi-Tenant (`Workspace` → `Project`):** Organização por espaços de trabalho com propriedade única (`Owner` com proteção referencial) e permissões em dois níveis (`WorkspaceRole`: `Owner`, `Admin`, `Member`; `ProjectRole`: `Admin`, `Editor`, `Viewer`).
- **Isolamento Vetorial por Projeto:** Cada `Project` possui exatamente 1 collection isolada no ChromaDB (`ChromaCollectionName`). Bots do mesmo projeto partilham essa base de conhecimento; projetos distintos nunca se cruzam.
- **Biblioteca Partilhada de Documentos:** Os ficheiros pertencem ao `Workspace` com deduplicação automática por SHA-256 (`FileHash`) e associação N:N aos projetos (`ProjectDocuments`). Desassociar de um projeto remove apenas os vetores dessa collection sem afetar outros projetos.
- **Dois Modos de Assistente:**
  - **Chatbot (Q&A):** Respostas fundamentadas exclusivamente nos documentos indexados no projeto.
  - **Agente (`Agent`):** Além de Q&A, executa ações reutilizáveis (`AgentActions`) configuradas por bot (`BotActions`):
    - **Webhooks:** Pedidos HTTP enviados pelo backend C# com suporte opcional a headers encriptados, assinatura HMAC-SHA256 e timeout configurável.
    - **Eventos JS (`JsEvent`):** Disparo de `CustomEvent('ragAgentAction')` diretamente no browser do site cliente.
    - **Confirmações interativas:** Suporte a confirmação prévia no chat para ações sensíveis (`RequiresConfirmation`).
- **Preview ao Vivo & Métricas Limpas:** Histórico unificado em MySQL (`ChatSessions` + `ChatMessages`) com ordenação por `LastMessageAt`, medição de latência (`LatencyMs`) e separação entre testes internos (`IsPreview = true`) e tráfego real.
- **Autenticação & Segurança:** Baseada em ASP.NET Core Identity com cargos globais (`SuperAdmin`, `Suporte`, `User`), `RoleClaims`/`UserClaims`, Lockout, Confirmação de Email, Login Externo (Google e GitHub) e 2FA (Authenticator).

---

## Pré-visualização do Dashboard

![Dashboard AutoRAG](docs/images/dashboard.png)

---

## Arquitetura da Solução (`AutoRAG.sln`)

A solução está estruturada em **4 projetos** (backend/frontend em **`.NET 10.0`** + microsserviço de IA em **Python**):

| Projeto | Tecnologia | Responsabilidade |
| :--- | :--- | :--- |
| **`src/AutoRAG.Web`** | ASP.NET Core MVC (`.NET 10.0`) | Painel de gestão (Bootstrap 5.3 + Bootstrap Icons), autenticação/autorização, upload de documentos, Preview ao vivo, serviço público do `widget.js` e cliente HTTP para o motor Python. |
| **`src/AutoRAG.Core`** | Class Library (`.NET 10.0`) | Entidades de domínio (`Workspace`, `Project`, `Document`, `Bot`, `AgentAction`, `ChatSession`, `ChatMessage`, etc.) e `Enums`, livres de dependências de persistência. |
| **`src/AutoRAG.Data`** | Class Library (`.NET 10.0`) | `AppDbContext` (EF Core 10 + `MySql.EntityFrameworkCore`), Fluent API, índices compostos, `CHECK` constraints nativos e migrations. |
| **`src/AutoRAG.RagEngine`** | Python + FastAPI | Microsserviço *stateless* face ao MySQL: ingestão, chunking, ChromaDB, Hybrid Search (Vetorial + BM25/RRF), Query Rewriter, Reranker (`BAAI/bge-reranker-base`), cache SQLite de embeddings e integração Ollama/OpenAI. |

> **Fronteira estrita C# ↔ Python:** O frontend (`widget.js`) nunca comunica diretamente com a base de dados e o `AutoRAG.RagEngine` nunca acede ao MySQL. Todo o tráfego passa pelo `AutoRAG.Web`, que valida `WidgetToken`/`AllowedOrigins`, lê o contexto no MySQL e comunica com o Python via HTTP autenticado por `X-API-Key`.

---

## Base de Dados (`bd_autorag`)

- **SGBD:** MySQL Community Server **8.4+** (motor **InnoDB**).
- **Estrutura:** **19 tabelas** sincronizadas via EF Core Migrations:
  - **11 tabelas de domínio:** `Workspaces`, `WorkspaceMembers`, `Projects`, `ProjectMembers`, `Documents`, `ProjectDocuments`, `Bots`, `AgentActions`, `BotActions`, `ChatSessions`, `ChatMessages`.
  - **7 tabelas ASP.NET Core Identity:** `AspNetUsers`, `AspNetRoles`, `AspNetUserRoles`, `AspNetRoleClaims`, `AspNetUserClaims`, `AspNetUserLogins`, `AspNetUserTokens`.
  - **1 tabela de controlo:** `__EFMigrationsHistory`.

### Diagrama ER (Notação de Chen)

Representa as **13 entidades** e **18 relações** da base de dados `bd_autorag`. Como num modelo ER conceptual, as **5 tabelas associativas N:N** (`WorkspaceMembers`, `ProjectMembers`, `ProjectDocuments`, `BotActions` e `AspNetUserRoles`) aparecem como ligações `N:M` diretas com os respetivos atributos, e a tabela técnica `__EFMigrationsHistory` é omitida.

![Diagrama ER da base de dados bd_autorag](docs/images/diagrama-er.svg)

---

## Pré-requisitos e Arranque Local

### Pré-requisitos
- [.NET 10 SDK](https://dotnet.microsoft.com/) e **Visual Studio 2022+** (ou VS Code)
- **MySQL 8.4+** em execução (`localhost:3306`, motor `InnoDB`)
- **Python 3.11+** (para o `AutoRAG.RagEngine`)
- **LibMan CLI** (`dotnet tool install -g Microsoft.Web.LibraryManager.Cli`)

### 1. Abrir a solução
Abre o ficheiro [AutoRAG.sln](AutoRAG.sln) no Visual Studio ou abre a raiz do repositório no terminal.

### 2. Restaurar bibliotecas frontend (Bootstrap 5.3 + Icons)
```bash
cd src/AutoRAG.Web
libman restore
