namespace AutoRAG.Core.Enums;

public enum WorkspaceRole
{
    Owner,   // Único por Workspace (controlo total, transferir propriedade, apagar Workspace)
    Admin,   // Gere membros, biblioteca de documentos e todos os projetos do Workspace
    Member   // Acede apenas aos projetos onde for adicionado em ProjectMembers
}

public enum ProjectRole
{
    Admin,   // Gere membros do projeto, bots, ações e definições
    Editor,  // Carrega/associa documentos, edita bots e testa na Preview
    Viewer   // Apenas leitura (documentos, histórico e estatísticas)
}

public enum DocumentStatus
{
    Pending,
    Processing,
    Ready,
    Error
}

public enum BotType
{
    Chatbot,
    Agent
}

public enum ActionType
{
    Webhook,
    JsEvent
}

public enum MessageRole
{
    User,
    Assistant
}