using AutoRAG.Core.Enums;

namespace AutoRAG.Core.Entities;

public class Bot
{
    public int Id { get; set; }
    public int ProjectId { get; set; }
    public Project Project { get; set; } = null!;

    public string Name { get; set; } = string.Empty;
    public BotType Type { get; set; } = BotType.Chatbot;
    public string WidgetToken { get; set; } = Guid.NewGuid().ToString("N");
    public string? AllowedOrigins { get; set; }
    public string WelcomeMessage { get; set; } = "Olá! Em que posso ajudar?";
    public string ThemeColor { get; set; } = "#111827";
    public bool IsActive { get; set; } = true;
    public DateTime CreatedAt { get; set; } = DateTime.UtcNow;

    // Navegações
    public ICollection<BotAction> BotActions { get; set; } = new List<BotAction>();
    public ICollection<ChatSession> ChatSessions { get; set; } = new List<ChatSession>();
}

public class AgentAction
{
    public int Id { get; set; }
    public int ProjectId { get; set; }
    public Project Project { get; set; } = null!;

    public string ActionName { get; set; } = string.Empty;
    public string Description { get; set; } = string.Empty;
    public ActionType ActionType { get; set; } = ActionType.Webhook;
    public string? EndpointUrl { get; set; }
    public string? HttpMethod { get; set; } = "POST";
    public string? ParametersSchemaJson { get; set; }
    public bool RequiresConfirmation { get; set; } = false;
    public int TimeoutSeconds { get; set; } = 10;
    public string? AuthHeadersEncrypted { get; set; }
    public string? WebhookSecretEncrypted { get; set; }
    public DateTime CreatedAt { get; set; } = DateTime.UtcNow;

    // Navegações
    public ICollection<BotAction> BotActions { get; set; } = new List<BotAction>();
}

public class BotAction
{
    public int BotId { get; set; }
    public Bot Bot { get; set; } = null!;

    public int ActionId { get; set; }
    public AgentAction Action { get; set; } = null!;

    public bool IsEnabled { get; set; } = true;
}