using AutoRAG.Core.Enums;

namespace AutoRAG.Core.Entities;

public class ChatSession
{

    public Guid Id { get; set; } = Guid.NewGuid();
    public int BotId { get; set; }
    public Bot Bot { get; set; } = null!;

    public bool IsPreview { get; set; }
    public string? StartedByUserId { get; set; }
    public ApplicationUser? StartedByUser { get; set; }

    public string? VisitorOrigin { get; set; }
    public DateTime StartedAt { get; set; } = DateTime.UtcNow;
    public DateTime LastMessageAt { get; set; } = DateTime.UtcNow;

    // Navegações
    public ICollection<ChatMessage> Messages { get; set; } = new List<ChatMessage>();
}

public class ChatMessage
{

    public long Id { get; set; }
    public Guid SessionId { get; set; }
    public ChatSession Session { get; set; } = null!;
    public int? LatencyMs { get; set; }
    public MessageRole Role { get; set; }
    public string Content { get; set; } = string.Empty;
    public string? SourcesJson { get; set; }
    public string? TriggeredActionJson { get; set; }
    public DateTime CreatedAt { get; set; } = DateTime.UtcNow;
}