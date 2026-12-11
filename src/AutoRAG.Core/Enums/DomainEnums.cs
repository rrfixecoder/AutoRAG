namespace AutoRAG.Core.Enums;

public enum ProjectRole
{
    Owner,
    Editor,
    Viewer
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