using AutoRAG.Core.Entities;
using Microsoft.AspNetCore.Identity.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore;

namespace AutoRAG.Data;

public class AppDbContext : IdentityDbContext<ApplicationUser>
{
    public AppDbContext(DbContextOptions<AppDbContext> options) : base(options)
    {
    }

    public DbSet<Workspace> Workspaces => Set<Workspace>();
    public DbSet<WorkspaceMember> WorkspaceMembers => Set<WorkspaceMember>();
    public DbSet<Project> Projects => Set<Project>();
    public DbSet<ProjectMember> ProjectMembers => Set<ProjectMember>();
    public DbSet<Document> Documents => Set<Document>();
    public DbSet<ProjectDocument> ProjectDocuments => Set<ProjectDocument>();
    public DbSet<Bot> Bots => Set<Bot>();
    public DbSet<AgentAction> AgentActions => Set<AgentAction>();
    public DbSet<BotAction> BotActions => Set<BotAction>();
    public DbSet<ChatSession> ChatSessions => Set<ChatSession>();
    public DbSet<ChatMessage> ChatMessages => Set<ChatMessage>();

    protected override void OnModelCreating(ModelBuilder builder)
    {
        // Obrigatório chamar primeiro para configurar as tabelas do Identity
        base.OnModelCreating(builder);

        builder.Entity<ApplicationUser>(e =>
        {
            e.Property(u => u.FullName).HasMaxLength(150).IsRequired();
            e.Property(u => u.AvatarUrl).HasMaxLength(500);
            e.Property(u => u.IsActive).HasDefaultValue(true).ValueGeneratedNever();
        });

        builder.Entity<Workspace>(e =>
        {
            e.Property(w => w.Name).HasMaxLength(150).IsRequired();
            e.Property(w => w.Slug).HasMaxLength(100).IsRequired();
            e.HasIndex(w => w.Slug).IsUnique();

            // Impede apagar um utilizador no MySQL enquanto for Owner de algum Workspace
            e.HasOne(w => w.Owner)
                .WithMany(u => u.OwnedWorkspaces)
                .HasForeignKey(w => w.OwnerId)
                .OnDelete(DeleteBehavior.Restrict);
        });

        // N:N Users <-> Workspaces
        builder.Entity<WorkspaceMember>(e =>
        {
            e.HasKey(wm => new { wm.UserId, wm.WorkspaceId });
            e.Property(wm => wm.Role).HasConversion<string>().HasMaxLength(32);

            e.HasOne(wm => wm.User)
                .WithMany(u => u.WorkspaceMembers)
                .HasForeignKey(wm => wm.UserId)
                .OnDelete(DeleteBehavior.Cascade);

            e.HasOne(wm => wm.Workspace)
                .WithMany(w => w.Members)
                .HasForeignKey(wm => wm.WorkspaceId)
                .OnDelete(DeleteBehavior.Cascade);
        });

        builder.Entity<Project>(e =>
        {
            e.Property(p => p.Name).HasMaxLength(150).IsRequired();
            e.Property(p => p.Description).HasMaxLength(500);
            e.Property(p => p.ChromaCollectionName).HasMaxLength(128).IsRequired();
            e.HasIndex(p => p.ChromaCollectionName).IsUnique();
            e.Property(p => p.SystemPromptContext).HasColumnType("text");
            e.Property(p => p.GlossaryJson).HasColumnType("json");

            e.HasOne(p => p.Workspace)
                .WithMany(w => w.Projects)
                .HasForeignKey(p => p.WorkspaceId)
                .OnDelete(DeleteBehavior.Cascade);
        });

        // N:N Users <-> Projects
        builder.Entity<ProjectMember>(e =>
        {
            e.HasKey(pm => new { pm.UserId, pm.ProjectId });
            e.Property(pm => pm.Role).HasConversion<string>().HasMaxLength(32);

            e.HasOne(pm => pm.User)
                .WithMany(u => u.ProjectMembers)
                .HasForeignKey(pm => pm.UserId)
                .OnDelete(DeleteBehavior.Cascade);

            e.HasOne(pm => pm.Project)
                .WithMany(p => p.Members)
                .HasForeignKey(pm => pm.ProjectId)
                .OnDelete(DeleteBehavior.Cascade);
        });

        builder.Entity<Document>(e =>
        {
            e.ToTable(t =>
            {
                t.HasCheckConstraint("CK_Documents_FileSizeBytes", "`FileSizeBytes` > 0");
            });

            e.Property(d => d.FileName).HasMaxLength(255).IsRequired();
            e.Property(d => d.FileType).HasMaxLength(50).IsRequired();
            e.Property(d => d.StoragePath).HasMaxLength(500).IsRequired();
            e.Property(d => d.FileHash).HasColumnType("char(64)").IsRequired();

            // Impede duplicados dentro do mesmo Workspace, mas permite o mesmo ficheiro em Workspaces diferentes
            e.HasIndex(d => new { d.WorkspaceId, d.FileHash }).IsUnique();

            e.HasOne(d => d.Workspace)
                .WithMany(w => w.Documents)
                .HasForeignKey(d => d.WorkspaceId)
                .OnDelete(DeleteBehavior.Cascade);

            e.HasOne(d => d.UploadedByUser)
                .WithMany(u => u.UploadedDocuments)
                .HasForeignKey(d => d.UploadedByUserId)
                .OnDelete(DeleteBehavior.SetNull);
        });

        // N:N Projects <-> Documents
        builder.Entity<ProjectDocument>(e =>
        {
            e.HasKey(pd => new { pd.ProjectId, pd.DocumentId });
            e.Property(pd => pd.Status).HasConversion<string>().HasMaxLength(32);
            e.Property(pd => pd.ErrorMessage).HasColumnType("text");

            e.HasOne(pd => pd.Project)
                .WithMany(p => p.ProjectDocuments)
                .HasForeignKey(pd => pd.ProjectId)
                .OnDelete(DeleteBehavior.Cascade);

            e.HasOne(pd => pd.Document)
                .WithMany(d => d.ProjectDocuments)
                .HasForeignKey(pd => pd.DocumentId)
                .OnDelete(DeleteBehavior.Cascade);
        });

        builder.Entity<Bot>(e =>
        {
            e.Property(b => b.Name).HasMaxLength(150).IsRequired();
            e.Property(b => b.Type).HasConversion<string>().HasMaxLength(32);
            e.Property(b => b.WidgetToken).HasMaxLength(64).IsRequired();
            e.HasIndex(b => b.WidgetToken).IsUnique();
            e.Property(b => b.AllowedOrigins).HasMaxLength(1000);
            e.Property(b => b.WelcomeMessage).HasMaxLength(500);
            e.Property(b => b.ThemeColor).HasMaxLength(20);

            e.HasOne(b => b.Project)
                .WithMany(p => p.Bots)
                .HasForeignKey(b => b.ProjectId)
                .OnDelete(DeleteBehavior.Cascade);
        });

        builder.Entity<AgentAction>(e =>
        {
            e.ToTable(t =>
            {
                t.HasCheckConstraint("CK_AgentActions_TimeoutSeconds", "`TimeoutSeconds` BETWEEN 1 AND 60");
                t.HasCheckConstraint(
                    "CK_AgentActions_WebhookEndpoint",
                    "`ActionType` <> 'Webhook' OR (`EndpointUrl` IS NOT NULL AND `EndpointUrl` <> '')");
            });

            e.Property(a => a.ActionName).HasMaxLength(100).IsRequired();
            e.Property(a => a.Description).HasMaxLength(500).IsRequired();
            e.Property(a => a.ActionType).HasConversion<string>().HasMaxLength(32);
            e.Property(a => a.EndpointUrl).HasMaxLength(500);
            e.Property(a => a.HttpMethod).HasMaxLength(10);
            e.Property(a => a.ParametersSchemaJson).HasColumnType("json");
            e.Property(a => a.RequiresConfirmation).HasDefaultValue(false);
            e.Property(a => a.TimeoutSeconds).HasDefaultValue(10).ValueGeneratedNever();
            e.Property(a => a.AuthHeadersEncrypted).HasColumnType("text");
            e.Property(a => a.WebhookSecretEncrypted).HasMaxLength(512);

            // Impede duas ações com o mesmo nome dentro do mesmo projeto
            e.HasIndex(a => new { a.ProjectId, a.ActionName }).IsUnique();

            e.HasOne(a => a.Project)
                .WithMany(p => p.AgentActions)
                .HasForeignKey(a => a.ProjectId)
                .OnDelete(DeleteBehavior.Cascade);
        });

        // N:N Bots <-> AgentActions
        builder.Entity<BotAction>(e =>
        {
            e.HasKey(ba => new { ba.BotId, ba.ActionId });

            e.HasOne(ba => ba.Bot)
                .WithMany(b => b.BotActions)
                .HasForeignKey(ba => ba.BotId)
                .OnDelete(DeleteBehavior.Cascade);

            e.HasOne(ba => ba.Action)
                .WithMany(a => a.BotActions)
                .HasForeignKey(ba => ba.ActionId)
                .OnDelete(DeleteBehavior.Cascade);
        });

        builder.Entity<ChatSession>(e =>
        {
            e.Property(s => s.Id).HasColumnType("char(36)");
            e.Property(s => s.VisitorOrigin).HasMaxLength(255);

            // Ordenação rápida por mensagem mais recente (real vs. preview)
            e.HasIndex(s => new { s.BotId, s.IsPreview, s.LastMessageAt })
                .HasDatabaseName("IX_ChatSessions_BotId_IsPreview_LastMessageAt");

            e.HasOne(s => s.Bot)
                .WithMany(b => b.ChatSessions)
                .HasForeignKey(s => s.BotId)
                .OnDelete(DeleteBehavior.Cascade);

            e.HasOne(s => s.StartedByUser)
                .WithMany(u => u.PreviewSessions)
                .HasForeignKey(s => s.StartedByUserId)
                .OnDelete(DeleteBehavior.SetNull);
        });

        builder.Entity<ChatMessage>(e =>
        {
            e.ToTable(t =>
            {
                t.HasCheckConstraint("CK_ChatMessages_LatencyMs", "`LatencyMs` IS NULL OR `LatencyMs` >= 0");
            });

            e.Property(m => m.SessionId).HasColumnType("char(36)");
            e.Property(m => m.Role).HasConversion<string>().HasMaxLength(32);
            e.Property(m => m.Content).HasColumnType("text").IsRequired();
            e.Property(m => m.SourcesJson).HasColumnType("json");
            e.Property(m => m.TriggeredActionJson).HasColumnType("json");

            e.HasIndex(m => new { m.SessionId, m.CreatedAt })
                .HasDatabaseName("IX_ChatMessages_SessionId_CreatedAt");

            e.HasOne(m => m.Session)
                .WithMany(s => s.Messages)
                .HasForeignKey(m => m.SessionId)
                .OnDelete(DeleteBehavior.Cascade);
        });
    }
}