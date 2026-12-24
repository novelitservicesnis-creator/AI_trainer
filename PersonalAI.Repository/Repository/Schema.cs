using Microsoft.Data.SqlClient;
using System.Text.Json;
using System.Text.RegularExpressions;

public static class Schema
{
    // Catalog-only, fixed SELECT statements. No caller-provided SQL is executed.
    static readonly Dictionary<string,string> Queries = new()
    {
        ["tables"]="SELECT SCHEMA_NAME(schema_id) AS [schema], name AS [table] FROM sys.tables WHERE is_ms_shipped=0 ORDER BY 1,2",
        ["columns"]="""
            SELECT SCHEMA_NAME(t.schema_id) AS [schema],t.name AS [table],c.name AS [column],
                TYPE_NAME(c.user_type_id) AS [type],c.max_length AS maxLength,c.precision,c.scale,
                c.is_nullable AS nullable,c.is_identity AS [identity]
            FROM sys.tables t JOIN sys.columns c ON c.object_id=t.object_id
            WHERE t.is_ms_shipped=0 ORDER BY 1,2,c.column_id
            """,
        ["indexes"]="""
            SELECT SCHEMA_NAME(t.schema_id) AS [schema],t.name AS [table],i.name,i.is_primary_key AS primaryKey,
                i.is_unique AS isUnique,i.type_desc AS [type],c.name AS [column],ic.key_ordinal AS ordinal,
                ic.is_included_column AS included
            FROM sys.tables t JOIN sys.indexes i ON i.object_id=t.object_id
            JOIN sys.index_columns ic ON ic.object_id=i.object_id AND ic.index_id=i.index_id
            JOIN sys.columns c ON c.object_id=t.object_id AND c.column_id=ic.column_id
            WHERE t.is_ms_shipped=0 AND i.index_id>0 ORDER BY 1,2,3,ic.index_column_id
            """,
        ["foreignKeys"]="""
            SELECT OBJECT_SCHEMA_NAME(f.parent_object_id) AS [schema],OBJECT_NAME(f.parent_object_id) AS [table],
                f.name,COL_NAME(f.parent_object_id,c.parent_column_id) AS [column],
                OBJECT_SCHEMA_NAME(f.referenced_object_id) AS referencedSchema,OBJECT_NAME(f.referenced_object_id) AS referencedTable,
                COL_NAME(f.referenced_object_id,c.referenced_column_id) AS referencedColumn
            FROM sys.foreign_keys f JOIN sys.foreign_key_columns c ON c.constraint_object_id=f.object_id
            ORDER BY 1,2,3,c.constraint_column_id
            """,
        ["constraints"]="""
            SELECT SCHEMA_NAME(schema_id) AS [schema],OBJECT_NAME(parent_object_id) AS [table],name,type_desc AS [type] FROM sys.objects
            WHERE type IN ('C','D','PK','UQ','F') AND is_ms_shipped=0 ORDER BY 1,2,3
            """,
        ["modules"]="""
            SELECT SCHEMA_NAME(o.schema_id) AS [schema],o.name,o.type_desc AS [type],
                OBJECT_NAME(o.parent_object_id) AS parent,OBJECT_SCHEMA_NAME(o.parent_object_id) AS parentSchema
            FROM sys.objects o
            WHERE o.type IN ('P','V','FN','IF','TF','TR') AND o.is_ms_shipped=0 ORDER BY 1,2
            """,
        ["dependencies"]="""
            SELECT DISTINCT OBJECT_SCHEMA_NAME(referencing_id) AS [schema],OBJECT_NAME(referencing_id) AS name,
                COALESCE(referenced_schema_name,OBJECT_SCHEMA_NAME(referenced_id)) AS referencedSchema,referenced_entity_name AS referencedObject
            FROM sys.sql_expression_dependencies WHERE referencing_class=1 AND referenced_database_name IS NULL AND referenced_server_name IS NULL AND referenced_entity_name IS NOT NULL ORDER BY 1,2,3,4
            """
    };

    public static async Task Read(string connection,string directory,CancellationToken token)
    {
        var settings=new SqlConnectionStringBuilder(connection) { ApplicationIntent=ApplicationIntent.ReadOnly };
        if(string.IsNullOrWhiteSpace(settings.InitialCatalog) || settings.AttachDBFilename.Length>0)
            throw new ApplicationException("Specify a database name without an attached file.");
        await using var db=new SqlConnection(settings.ConnectionString);
        await db.OpenAsync(token);
        var result=new Dictionary<string,List<Dictionary<string,object?>>>();
        foreach(var (section,sql) in Queries)
        {
            using var cmd=new SqlCommand(sql,db);
            await using var reader=await cmd.ExecuteReaderAsync(token);
            var rows=result[section]=[];
            while(await reader.ReadAsync(token))
            {
                var row=new Dictionary<string,object?>();
                for(int i=0;i<reader.FieldCount;i++)
                {
                    object? value=reader.IsDBNull(i) ? null : reader.GetValue(i);
                    if(value is string s && Regex.IsMatch(s,@"(?i)(password|secret|api[_-]?key|private key|access[_-]?token)\s*[:=]|-----BEGIN "))
                        value="[sensitive definition omitted]";
                    row[reader.GetName(i)]=value;
                }
                rows.Add(row);
            }
        }
        await File.WriteAllTextAsync(Path.Combine(directory,"Catalog.json"),JsonSerializer.Serialize(result),token);
    }
}
