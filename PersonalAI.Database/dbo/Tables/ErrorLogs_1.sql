CREATE TABLE [dbo].[ErrorLogs] (
    [Id]          BIGINT         IDENTITY (1, 1) NOT NULL,
    [MethodName]  NVARCHAR (100) NOT NULL,
    [ServiceUrl]  NVARCHAR (100) NOT NULL,
    [ErrorType]   NVARCHAR (100) NOT NULL,
    [ErrorDetail] NVARCHAR (MAX) NOT NULL,
    [CreatedBy]   INT            NULL,
    [CreatedDate] DATETIME2 (7)  NOT NULL,
    [RequestId]   NVARCHAR (MAX) NOT NULL,
    CONSTRAINT [PK_ErrorLogs] PRIMARY KEY CLUSTERED ([Id] ASC)
);


GO
CREATE NONCLUSTERED INDEX [IX_ErrorLogs_CreatedDate]
    ON [dbo].[ErrorLogs]([CreatedDate] ASC);

