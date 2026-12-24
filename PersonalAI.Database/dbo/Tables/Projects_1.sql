CREATE TABLE [dbo].[Projects] (
    [Id]   INT            IDENTITY (1, 1) NOT NULL,
    [Name] NVARCHAR (450) COLLATE Latin1_General_100_CI_AS NOT NULL,
    [Root] NVARCHAR (450) NOT NULL,
    CONSTRAINT [PK_Projects] PRIMARY KEY CLUSTERED ([Id] ASC)
);


GO
CREATE UNIQUE NONCLUSTERED INDEX [IX_Projects_Root]
    ON [dbo].[Projects]([Root] ASC);


GO
CREATE UNIQUE NONCLUSTERED INDEX [IX_Projects_Name]
    ON [dbo].[Projects]([Name] ASC);

