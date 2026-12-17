using AutoRAG.Core.Enums;

namespace AutoRAG.Core.Entities;

public class Document
{
    public int Id { get; set; }
    public string? UploadedByUserId { get; set; }
    public ApplicationUser? UploadedByUser { get; set; }

    public string FileName { get; set; } = string.Empty;
    public string FileType { get; set; } = string.Empty;
    public long FileSizeBytes { get; set; }
    public string StoragePath { get; set; } = string.Empty;
    public DateTime UploadedAt { get; set; } = DateTime.UtcNow;

    // Navegações
    public int WorkspaceId { get; set; }
    public Workspace Workspace { get; set; } = null!;

    public string FileHash { get; set; } = string.Empty; // SHA-256 hex (64 chars)
    public ICollection<ProjectDocument> ProjectDocuments { get; set; } = new List<ProjectDocument>();
}

public class ProjectDocument
{
    public int ProjectId { get; set; }
    public Project Project { get; set; } = null!;

    public int DocumentId { get; set; }
    public Document Document { get; set; } = null!;

    public DocumentStatus Status { get; set; } = DocumentStatus.Pending;
    public int ChunkCount { get; set; }
    public string? ErrorMessage { get; set; }
    public DateTime LinkedAt { get; set; } = DateTime.UtcNow;
}