using Microsoft.AspNetCore.Identity;

namespace AutoRAG.Core.Entities;

public class ApplicationUser : IdentityUser
{
    public string FullName { get; set; } = string.Empty;
    public DateTime CreatedAt { get; set; } = DateTime.UtcNow;

    // Navegações
    public ICollection<ProjectMember> ProjectMembers { get; set; } = new List<ProjectMember>();
    public ICollection<Document> UploadedDocuments { get; set; } = new List<Document>();
    public ICollection<ChatSession> PreviewSessions { get; set; } = new List<ChatSession>();
}