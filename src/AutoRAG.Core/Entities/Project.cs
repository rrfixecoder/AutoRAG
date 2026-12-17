using AutoRAG.Core.Enums;

namespace AutoRAG.Core.Entities;

public class Project
{
    public int Id { get; set; }
    public string Name { get; set; } = string.Empty;
    public string? Description { get; set; }

    // Mapeamento 1:1 com a collection isolada no ChromaDB
    public string ChromaCollectionName { get; set; } = string.Empty;

    public string? SystemPromptContext { get; set; }
    public string? GlossaryJson { get; set; }
    public DateTime CreatedAt { get; set; } = DateTime.UtcNow;

    // Navegações
    public int WorkspaceId { get; set; }
    public Workspace Workspace { get; set; } = null!;
    public ICollection<ProjectMember> Members { get; set; } = new List<ProjectMember>();
    public ICollection<ProjectDocument> ProjectDocuments { get; set; } = new List<ProjectDocument>();
    public ICollection<Bot> Bots { get; set; } = new List<Bot>();
    public ICollection<AgentAction> AgentActions { get; set; } = new List<AgentAction>();
}

public class ProjectMember
{
    public string UserId { get; set; } = string.Empty;
    public ApplicationUser User { get; set; } = null!;

    public int ProjectId { get; set; }
    public Project Project { get; set; } = null!;

    public ProjectRole Role { get; set; } = ProjectRole.Editor;
    public DateTime JoinedAt { get; set; } = DateTime.UtcNow;
}