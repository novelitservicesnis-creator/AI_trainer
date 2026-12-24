CREATE TABLE dbo.Projects (
    Id int IDENTITY(1,1) NOT NULL CONSTRAINT PK_Projects PRIMARY KEY,
    Name nvarchar(450) COLLATE Latin1_General_100_CI_AS NOT NULL,
    Root nvarchar(450) NOT NULL
);
GO
CREATE UNIQUE INDEX IX_Projects_Name ON dbo.Projects(Name);
GO
CREATE UNIQUE INDEX IX_Projects_Root ON dbo.Projects(Root);
