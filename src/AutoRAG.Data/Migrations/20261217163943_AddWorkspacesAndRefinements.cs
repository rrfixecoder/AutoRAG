using System;
using Microsoft.EntityFrameworkCore.Migrations;
using MySql.EntityFrameworkCore.Metadata;

#nullable disable

namespace AutoRAG.Data.Migrations
{
    /// <inheritdoc />
    public partial class AddWorkspacesAndRefinements : Migration
    {
        /// <inheritdoc />
        protected override void Up(MigrationBuilder migrationBuilder)
        {


            migrationBuilder.AddColumn<int>(
                name: "WorkspaceId",
                table: "Projects",
                type: "int",
                nullable: false,
                defaultValue: 0);

            migrationBuilder.AddColumn<string>(
                name: "FileHash",
                table: "Documents",
                type: "char(64)",
                nullable: false,
                defaultValue: "");

            migrationBuilder.AddColumn<int>(
                name: "WorkspaceId",
                table: "Documents",
                type: "int",
                nullable: false,
                defaultValue: 0);

            migrationBuilder.AddColumn<DateTime>(
                name: "LastMessageAt",
                table: "ChatSessions",
                type: "datetime(6)",
                nullable: false,
                defaultValue: new DateTime(1, 1, 1, 0, 0, 0, 0, DateTimeKind.Unspecified));

            migrationBuilder.AddColumn<int>(
                name: "LatencyMs",
                table: "ChatMessages",
                type: "int",
                nullable: true);

            migrationBuilder.AddColumn<string>(
                name: "AvatarUrl",
                table: "AspNetUsers",
                type: "varchar(500)",
                maxLength: 500,
                nullable: true);

            migrationBuilder.AddColumn<bool>(
                name: "IsActive",
                table: "AspNetUsers",
                type: "tinyint(1)",
                nullable: false,
                defaultValue: true);

            migrationBuilder.AddColumn<string>(
                name: "AuthHeadersEncrypted",
                table: "AgentActions",
                type: "text",
                nullable: true);

            migrationBuilder.AddColumn<bool>(
                name: "RequiresConfirmation",
                table: "AgentActions",
                type: "tinyint(1)",
                nullable: false,
                defaultValue: false);

            migrationBuilder.AddColumn<int>(
                name: "TimeoutSeconds",
                table: "AgentActions",
                type: "int",
                nullable: false,
                defaultValue: 10);

            migrationBuilder.AddColumn<string>(
                name: "WebhookSecretEncrypted",
                table: "AgentActions",
                type: "varchar(512)",
                maxLength: 512,
                nullable: true);

            migrationBuilder.CreateTable(
                name: "Workspaces",
                columns: table => new
                {
                    Id = table.Column<int>(type: "int", nullable: false)
                        .Annotation("MySQL:ValueGenerationStrategy", MySQLValueGenerationStrategy.IdentityColumn),
                    Name = table.Column<string>(type: "varchar(150)", maxLength: 150, nullable: false),
                    Slug = table.Column<string>(type: "varchar(100)", maxLength: 100, nullable: false),
                    OwnerId = table.Column<string>(type: "varchar(255)", nullable: false),
                    CreatedAt = table.Column<DateTime>(type: "datetime(6)", nullable: false)
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_Workspaces", x => x.Id);
                    table.ForeignKey(
                        name: "FK_Workspaces_AspNetUsers_OwnerId",
                        column: x => x.OwnerId,
                        principalTable: "AspNetUsers",
                        principalColumn: "Id",
                        onDelete: ReferentialAction.Restrict);
                })
                .Annotation("MySQL:Charset", "utf8mb4");

            migrationBuilder.CreateTable(
                name: "WorkspaceMembers",
                columns: table => new
                {
                    UserId = table.Column<string>(type: "varchar(255)", nullable: false),
                    WorkspaceId = table.Column<int>(type: "int", nullable: false),
                    Role = table.Column<string>(type: "varchar(32)", maxLength: 32, nullable: false),
                    JoinedAt = table.Column<DateTime>(type: "datetime(6)", nullable: false)
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_WorkspaceMembers", x => new { x.UserId, x.WorkspaceId });
                    table.ForeignKey(
                        name: "FK_WorkspaceMembers_AspNetUsers_UserId",
                        column: x => x.UserId,
                        principalTable: "AspNetUsers",
                        principalColumn: "Id",
                        onDelete: ReferentialAction.Cascade);
                    table.ForeignKey(
                        name: "FK_WorkspaceMembers_Workspaces_WorkspaceId",
                        column: x => x.WorkspaceId,
                        principalTable: "Workspaces",
                        principalColumn: "Id",
                        onDelete: ReferentialAction.Cascade);
                })
                .Annotation("MySQL:Charset", "utf8mb4");

            migrationBuilder.CreateIndex(
                name: "IX_Projects_WorkspaceId",
                table: "Projects",
                column: "WorkspaceId");

            migrationBuilder.CreateIndex(
                name: "IX_Documents_WorkspaceId_FileHash",
                table: "Documents",
                columns: new[] { "WorkspaceId", "FileHash" },
                unique: true);

            migrationBuilder.AddCheckConstraint(
                name: "CK_Documents_FileSizeBytes",
                table: "Documents",
                sql: "`FileSizeBytes` > 0");

            migrationBuilder.CreateIndex(
                name: "IX_ChatSessions_BotId_IsPreview_LastMessageAt",
                table: "ChatSessions",
                columns: new[] { "BotId", "IsPreview", "LastMessageAt" });

            migrationBuilder.CreateIndex(
                name: "IX_ChatMessages_SessionId_CreatedAt",
                table: "ChatMessages",
                columns: new[] { "SessionId", "CreatedAt" });

            migrationBuilder.AddCheckConstraint(
                name: "CK_ChatMessages_LatencyMs",
                table: "ChatMessages",
                sql: "`LatencyMs` IS NULL OR `LatencyMs` >= 0");

            migrationBuilder.AddCheckConstraint(
                name: "CK_AgentActions_TimeoutSeconds",
                table: "AgentActions",
                sql: "`TimeoutSeconds` BETWEEN 1 AND 60");

            migrationBuilder.AddCheckConstraint(
                name: "CK_AgentActions_WebhookEndpoint",
                table: "AgentActions",
                sql: "`ActionType` <> 'Webhook' OR (`EndpointUrl` IS NOT NULL AND `EndpointUrl` <> '')");

            migrationBuilder.CreateIndex(
                name: "IX_WorkspaceMembers_WorkspaceId",
                table: "WorkspaceMembers",
                column: "WorkspaceId");

            migrationBuilder.CreateIndex(
                name: "IX_Workspaces_OwnerId",
                table: "Workspaces",
                column: "OwnerId");

            migrationBuilder.CreateIndex(
                name: "IX_Workspaces_Slug",
                table: "Workspaces",
                column: "Slug",
                unique: true);

            migrationBuilder.AddForeignKey(
                name: "FK_Documents_Workspaces_WorkspaceId",
                table: "Documents",
                column: "WorkspaceId",
                principalTable: "Workspaces",
                principalColumn: "Id",
                onDelete: ReferentialAction.Cascade);

            migrationBuilder.AddForeignKey(
                name: "FK_Projects_Workspaces_WorkspaceId",
                table: "Projects",
                column: "WorkspaceId",
                principalTable: "Workspaces",
                principalColumn: "Id",
                onDelete: ReferentialAction.Cascade);

            migrationBuilder.DropIndex(
                name: "IX_ChatSessions_BotId",
                table: "ChatSessions");

            migrationBuilder.DropIndex(
                name: "IX_ChatMessages_SessionId",
                table: "ChatMessages");
        }

        /// <inheritdoc />
        protected override void Down(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropForeignKey(
                name: "FK_Documents_Workspaces_WorkspaceId",
                table: "Documents");

            migrationBuilder.DropForeignKey(
                name: "FK_Projects_Workspaces_WorkspaceId",
                table: "Projects");

            migrationBuilder.DropTable(
                name: "WorkspaceMembers");

            migrationBuilder.DropTable(
                name: "Workspaces");

            migrationBuilder.DropIndex(
                name: "IX_Projects_WorkspaceId",
                table: "Projects");

            migrationBuilder.DropIndex(
                name: "IX_Documents_WorkspaceId_FileHash",
                table: "Documents");

            migrationBuilder.DropCheckConstraint(
                name: "CK_Documents_FileSizeBytes",
                table: "Documents");

            migrationBuilder.DropIndex(
                name: "IX_ChatSessions_BotId_IsPreview_LastMessageAt",
                table: "ChatSessions");

            migrationBuilder.DropIndex(
                name: "IX_ChatMessages_SessionId_CreatedAt",
                table: "ChatMessages");

            migrationBuilder.DropCheckConstraint(
                name: "CK_ChatMessages_LatencyMs",
                table: "ChatMessages");

            migrationBuilder.DropCheckConstraint(
                name: "CK_AgentActions_TimeoutSeconds",
                table: "AgentActions");

            migrationBuilder.DropCheckConstraint(
                name: "CK_AgentActions_WebhookEndpoint",
                table: "AgentActions");

            migrationBuilder.DropColumn(
                name: "WorkspaceId",
                table: "Projects");

            migrationBuilder.DropColumn(
                name: "FileHash",
                table: "Documents");

            migrationBuilder.DropColumn(
                name: "WorkspaceId",
                table: "Documents");

            migrationBuilder.DropColumn(
                name: "LastMessageAt",
                table: "ChatSessions");

            migrationBuilder.DropColumn(
                name: "LatencyMs",
                table: "ChatMessages");

            migrationBuilder.DropColumn(
                name: "AvatarUrl",
                table: "AspNetUsers");

            migrationBuilder.DropColumn(
                name: "IsActive",
                table: "AspNetUsers");

            migrationBuilder.DropColumn(
                name: "AuthHeadersEncrypted",
                table: "AgentActions");

            migrationBuilder.DropColumn(
                name: "RequiresConfirmation",
                table: "AgentActions");

            migrationBuilder.DropColumn(
                name: "TimeoutSeconds",
                table: "AgentActions");

            migrationBuilder.DropColumn(
                name: "WebhookSecretEncrypted",
                table: "AgentActions");

            migrationBuilder.CreateIndex(
                name: "IX_ChatSessions_BotId",
                table: "ChatSessions",
                column: "BotId");

            migrationBuilder.CreateIndex(
                name: "IX_ChatMessages_SessionId",
                table: "ChatMessages",
                column: "SessionId");
        }
    }
}
