CREATE TABLE dbo.ErrorLogs (
    Id bigint IDENTITY(1,1) NOT NULL CONSTRAINT PK_ErrorLogs PRIMARY KEY,
    MethodName nvarchar(100) NOT NULL,
    ServiceUrl nvarchar(100) NOT NULL,
    ErrorType nvarchar(100) NOT NULL,
    ErrorDetail nvarchar(max) NOT NULL,
    CreatedBy int NULL,
    CreatedDate datetime2(7) NOT NULL,
    RequestId nvarchar(max) NOT NULL
);
GO
CREATE INDEX IX_ErrorLogs_CreatedDate ON dbo.ErrorLogs(CreatedDate);
