CREATE TABLE IF NOT EXISTS `__EFMigrationsHistory` (
    `MigrationId` varchar(150) NOT NULL,
    `ProductVersion` varchar(32) NOT NULL,
    PRIMARY KEY (`MigrationId`)
);

START TRANSACTION;
CREATE TABLE `AspNetRoles` (
    `Id` varchar(255) NOT NULL,
    `Name` varchar(256) NULL,
    `NormalizedName` varchar(256) NULL,
    `ConcurrencyStamp` longtext NULL,
    PRIMARY KEY (`Id`)
);

CREATE TABLE `AspNetUsers` (
    `Id` varchar(255) NOT NULL,
    `FullName` varchar(150) NOT NULL,
    `CreatedAt` datetime(6) NOT NULL,
    `UserName` varchar(256) NULL,
    `NormalizedUserName` varchar(256) NULL,
    `Email` varchar(256) NULL,
    `NormalizedEmail` varchar(256) NULL,
    `EmailConfirmed` tinyint(1) NOT NULL,
    `PasswordHash` longtext NULL,
    `SecurityStamp` longtext NULL,
    `ConcurrencyStamp` longtext NULL,
    `PhoneNumber` longtext NULL,
    `PhoneNumberConfirmed` tinyint(1) NOT NULL,
    `TwoFactorEnabled` tinyint(1) NOT NULL,
    `LockoutEnd` datetime NULL,
    `LockoutEnabled` tinyint(1) NOT NULL,
    `AccessFailedCount` int NOT NULL,
    PRIMARY KEY (`Id`)
);

CREATE TABLE `Projects` (
    `Id` int NOT NULL AUTO_INCREMENT,
    `Name` varchar(150) NOT NULL,
    `Description` varchar(500) NULL,
    `ChromaCollectionName` varchar(128) NOT NULL,
    `SystemPromptContext` text NULL,
    `GlossaryJson` json NULL,
    `CreatedAt` datetime(6) NOT NULL,
    PRIMARY KEY (`Id`)
);

CREATE TABLE `AspNetRoleClaims` (
    `Id` int NOT NULL AUTO_INCREMENT,
    `RoleId` varchar(255) NOT NULL,
    `ClaimType` longtext NULL,
    `ClaimValue` longtext NULL,
    PRIMARY KEY (`Id`),
    CONSTRAINT `FK_AspNetRoleClaims_AspNetRoles_RoleId` FOREIGN KEY (`RoleId`) REFERENCES `AspNetRoles` (`Id`) ON DELETE CASCADE
);

CREATE TABLE `AspNetUserClaims` (
    `Id` int NOT NULL AUTO_INCREMENT,
    `UserId` varchar(255) NOT NULL,
    `ClaimType` longtext NULL,
    `ClaimValue` longtext NULL,
    PRIMARY KEY (`Id`),
    CONSTRAINT `FK_AspNetUserClaims_AspNetUsers_UserId` FOREIGN KEY (`UserId`) REFERENCES `AspNetUsers` (`Id`) ON DELETE CASCADE
);

CREATE TABLE `AspNetUserLogins` (
    `LoginProvider` varchar(255) NOT NULL,
    `ProviderKey` varchar(255) NOT NULL,
    `ProviderDisplayName` longtext NULL,
    `UserId` varchar(255) NOT NULL,
    PRIMARY KEY (`LoginProvider`, `ProviderKey`),
    CONSTRAINT `FK_AspNetUserLogins_AspNetUsers_UserId` FOREIGN KEY (`UserId`) REFERENCES `AspNetUsers` (`Id`) ON DELETE CASCADE
);

CREATE TABLE `AspNetUserRoles` (
    `UserId` varchar(255) NOT NULL,
    `RoleId` varchar(255) NOT NULL,
    PRIMARY KEY (`UserId`, `RoleId`),
    CONSTRAINT `FK_AspNetUserRoles_AspNetRoles_RoleId` FOREIGN KEY (`RoleId`) REFERENCES `AspNetRoles` (`Id`) ON DELETE CASCADE,
    CONSTRAINT `FK_AspNetUserRoles_AspNetUsers_UserId` FOREIGN KEY (`UserId`) REFERENCES `AspNetUsers` (`Id`) ON DELETE CASCADE
);

CREATE TABLE `AspNetUserTokens` (
    `UserId` varchar(255) NOT NULL,
    `LoginProvider` varchar(255) NOT NULL,
    `Name` varchar(255) NOT NULL,
    `Value` longtext NULL,
    PRIMARY KEY (`UserId`, `LoginProvider`, `Name`),
    CONSTRAINT `FK_AspNetUserTokens_AspNetUsers_UserId` FOREIGN KEY (`UserId`) REFERENCES `AspNetUsers` (`Id`) ON DELETE CASCADE
);

CREATE TABLE `Documents` (
    `Id` int NOT NULL AUTO_INCREMENT,
    `UploadedByUserId` varchar(255) NULL,
    `FileName` varchar(255) NOT NULL,
    `FileType` varchar(50) NOT NULL,
    `FileSizeBytes` bigint NOT NULL,
    `StoragePath` varchar(500) NOT NULL,
    `UploadedAt` datetime(6) NOT NULL,
    PRIMARY KEY (`Id`),
    CONSTRAINT `FK_Documents_AspNetUsers_UploadedByUserId` FOREIGN KEY (`UploadedByUserId`) REFERENCES `AspNetUsers` (`Id`) ON DELETE SET NULL
);

CREATE TABLE `AgentActions` (
    `Id` int NOT NULL AUTO_INCREMENT,
    `ProjectId` int NOT NULL,
    `ActionName` varchar(100) NOT NULL,
    `Description` varchar(500) NOT NULL,
    `ActionType` varchar(32) NOT NULL,
    `EndpointUrl` varchar(500) NULL,
    `HttpMethod` varchar(10) NULL,
    `ParametersSchemaJson` json NULL,
    `CreatedAt` datetime(6) NOT NULL,
    PRIMARY KEY (`Id`),
    CONSTRAINT `FK_AgentActions_Projects_ProjectId` FOREIGN KEY (`ProjectId`) REFERENCES `Projects` (`Id`) ON DELETE CASCADE
);

CREATE TABLE `Bots` (
    `Id` int NOT NULL AUTO_INCREMENT,
    `ProjectId` int NOT NULL,
    `Name` varchar(150) NOT NULL,
    `Type` varchar(32) NOT NULL,
    `WidgetToken` varchar(64) NOT NULL,
    `AllowedOrigins` varchar(1000) NULL,
    `WelcomeMessage` varchar(500) NOT NULL,
    `ThemeColor` varchar(20) NOT NULL,
    `IsActive` tinyint(1) NOT NULL,
    `CreatedAt` datetime(6) NOT NULL,
    PRIMARY KEY (`Id`),
    CONSTRAINT `FK_Bots_Projects_ProjectId` FOREIGN KEY (`ProjectId`) REFERENCES `Projects` (`Id`) ON DELETE CASCADE
);

CREATE TABLE `ProjectMembers` (
    `UserId` varchar(255) NOT NULL,
    `ProjectId` int NOT NULL,
    `Role` varchar(32) NOT NULL,
    `JoinedAt` datetime(6) NOT NULL,
    PRIMARY KEY (`UserId`, `ProjectId`),
    CONSTRAINT `FK_ProjectMembers_AspNetUsers_UserId` FOREIGN KEY (`UserId`) REFERENCES `AspNetUsers` (`Id`) ON DELETE CASCADE,
    CONSTRAINT `FK_ProjectMembers_Projects_ProjectId` FOREIGN KEY (`ProjectId`) REFERENCES `Projects` (`Id`) ON DELETE CASCADE
);

CREATE TABLE `ProjectDocuments` (
    `ProjectId` int NOT NULL,
    `DocumentId` int NOT NULL,
    `Status` varchar(32) NOT NULL,
    `ChunkCount` int NOT NULL,
    `ErrorMessage` text NULL,
    `LinkedAt` datetime(6) NOT NULL,
    PRIMARY KEY (`ProjectId`, `DocumentId`),
    CONSTRAINT `FK_ProjectDocuments_Documents_DocumentId` FOREIGN KEY (`DocumentId`) REFERENCES `Documents` (`Id`) ON DELETE CASCADE,
    CONSTRAINT `FK_ProjectDocuments_Projects_ProjectId` FOREIGN KEY (`ProjectId`) REFERENCES `Projects` (`Id`) ON DELETE CASCADE
);

CREATE TABLE `BotActions` (
    `BotId` int NOT NULL,
    `ActionId` int NOT NULL,
    `IsEnabled` tinyint(1) NOT NULL,
    PRIMARY KEY (`BotId`, `ActionId`),
    CONSTRAINT `FK_BotActions_AgentActions_ActionId` FOREIGN KEY (`ActionId`) REFERENCES `AgentActions` (`Id`) ON DELETE CASCADE,
    CONSTRAINT `FK_BotActions_Bots_BotId` FOREIGN KEY (`BotId`) REFERENCES `Bots` (`Id`) ON DELETE CASCADE
);

CREATE TABLE `ChatSessions` (
    `Id` char(36) NOT NULL,
    `BotId` int NOT NULL,
    `IsPreview` tinyint(1) NOT NULL,
    `StartedByUserId` varchar(255) NULL,
    `VisitorOrigin` varchar(255) NULL,
    `StartedAt` datetime(6) NOT NULL,
    PRIMARY KEY (`Id`),
    CONSTRAINT `FK_ChatSessions_AspNetUsers_StartedByUserId` FOREIGN KEY (`StartedByUserId`) REFERENCES `AspNetUsers` (`Id`) ON DELETE SET NULL,
    CONSTRAINT `FK_ChatSessions_Bots_BotId` FOREIGN KEY (`BotId`) REFERENCES `Bots` (`Id`) ON DELETE CASCADE
);

CREATE TABLE `ChatMessages` (
    `Id` bigint NOT NULL AUTO_INCREMENT,
    `SessionId` char(36) NOT NULL,
    `Role` varchar(32) NOT NULL,
    `Content` text NOT NULL,
    `SourcesJson` json NULL,
    `TriggeredActionJson` json NULL,
    `CreatedAt` datetime(6) NOT NULL,
    PRIMARY KEY (`Id`),
    CONSTRAINT `FK_ChatMessages_ChatSessions_SessionId` FOREIGN KEY (`SessionId`) REFERENCES `ChatSessions` (`Id`) ON DELETE CASCADE
);

CREATE UNIQUE INDEX `IX_AgentActions_ProjectId_ActionName` ON `AgentActions` (`ProjectId`, `ActionName`);

CREATE INDEX `IX_AspNetRoleClaims_RoleId` ON `AspNetRoleClaims` (`RoleId`);

CREATE UNIQUE INDEX `RoleNameIndex` ON `AspNetRoles` (`NormalizedName`);

CREATE INDEX `IX_AspNetUserClaims_UserId` ON `AspNetUserClaims` (`UserId`);

CREATE INDEX `IX_AspNetUserLogins_UserId` ON `AspNetUserLogins` (`UserId`);

CREATE INDEX `IX_AspNetUserRoles_RoleId` ON `AspNetUserRoles` (`RoleId`);

CREATE INDEX `EmailIndex` ON `AspNetUsers` (`NormalizedEmail`);

CREATE UNIQUE INDEX `UserNameIndex` ON `AspNetUsers` (`NormalizedUserName`);

CREATE INDEX `IX_BotActions_ActionId` ON `BotActions` (`ActionId`);

CREATE INDEX `IX_Bots_ProjectId` ON `Bots` (`ProjectId`);

CREATE UNIQUE INDEX `IX_Bots_WidgetToken` ON `Bots` (`WidgetToken`);

CREATE INDEX `IX_ChatMessages_SessionId` ON `ChatMessages` (`SessionId`);

CREATE INDEX `IX_ChatSessions_BotId` ON `ChatSessions` (`BotId`);

CREATE INDEX `IX_ChatSessions_StartedByUserId` ON `ChatSessions` (`StartedByUserId`);

CREATE INDEX `IX_Documents_UploadedByUserId` ON `Documents` (`UploadedByUserId`);

CREATE INDEX `IX_ProjectDocuments_DocumentId` ON `ProjectDocuments` (`DocumentId`);

CREATE INDEX `IX_ProjectMembers_ProjectId` ON `ProjectMembers` (`ProjectId`);

CREATE UNIQUE INDEX `IX_Projects_ChromaCollectionName` ON `Projects` (`ChromaCollectionName`);

INSERT INTO `__EFMigrationsHistory` (`MigrationId`, `ProductVersion`)
VALUES ('20261211125328_InitialCreate', '10.0.15');

COMMIT;

