using Microsoft.EntityFrameworkCore;
using PersonalAI.Core;
using PersonalAI.Core.Models;

public static class ErrorLogWriter
{
    public static async Task WriteAsync(HttpContext context,string type,string detail)
    {
        using var scope=context.RequestServices.CreateScope();
        var db=scope.ServiceProvider.GetRequiredService<MasterEntities>();
        db.ErrorLogs.Add(new ErrorLog {
            MethodName=Short(context.GetEndpoint()?.DisplayName ?? context.Request.Method),
            ServiceUrl=Short(context.Request.Path.Value ?? "/"),
            ErrorType=Short(type),
            ErrorDetail=detail.Length>1000 ? detail[..1000] : detail,
            CreatedBy=UserId(context.Items["assistant"] as string),
            RequestId=context.TraceIdentifier
        });
        await db.SaveChangesAsync();
    }
    private static string Short(string value) => value.Length>100 ? value[..100] : value;
    private static int? UserId(string? identity)
    {
        if(identity is null || identity=="owner") return null;
        try {
            var fields=System.Text.Json.JsonSerializer.Deserialize<string[]>(identity);
            return fields?.Length>1 && int.TryParse(fields[1],out var id) ? id : null;
        } catch(System.Text.Json.JsonException) { return null; }
    }
}
