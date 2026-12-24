using Microsoft.EntityFrameworkCore;
using PersonalAI.Core;
using PersonalAI.Repository;
using System.Security.Cryptography;
using System.Text;

var builder = WebApplication.CreateBuilder(args);
var key = Environment.GetEnvironmentVariable("PERSONAL_AI_KEY") ?? builder.Configuration["PersonalAI:ApiKey"];
if (key is null || key.Length < 24) throw new InvalidOperationException("Set PERSONAL_AI_KEY or PersonalAI:ApiKey to at least 24 random characters.");
Directory.CreateDirectory(Engine.Home);
var port = builder.Configuration.GetValue<int?>("PERSONAL_AI_PORT") ?? 5078;
builder.WebHost.ConfigureKestrel(k => k.ListenLocalhost(port));
builder.Services.AddControllers();
var assistantOrigins=builder.Configuration.GetSection("PersonalAI:AllowedOrigins").Get<string[]>() ?? new[]{"http://localhost:5173","http://127.0.0.1:5173"};
builder.Services.AddCors(options=>options.AddPolicy("AssistantReact",policy=>policy.WithOrigins(assistantOrigins).WithMethods("POST").WithHeaders("Content-Type","Authorization")));
var registryConnection=builder.Configuration.GetConnectionString("PersonalAIRegistry");
if(string.IsNullOrWhiteSpace(registryConnection)) registryConnection=$"Data Source={Engine.Home}/registry.db";
builder.Services.AddDbContext<MasterEntities>(o => {
    if(registryConnection.Contains("Server=",StringComparison.OrdinalIgnoreCase)) o.UseSqlServer(registryConnection);
    else o.UseSqlite(registryConnection);
});
builder.Services.AddScoped<MasterUnitOfWork>();
builder.Services.AddAutoMapper(c => c.AddProfile<AutoMapperConfig>());
builder.Services.AddSingleton<Engine>();
var app = builder.Build();
if(app.Environment.IsDevelopment())
{
    app.UseSwaggerUI(o=>o.SwaggerEndpoint("/swagger/assistant.json","ALEX"));
    app.Use(async (ctx,next)=>{
        if(ctx.Request.Path=="/swagger/assistant.json")
            await ctx.Response.SendFileAsync(Path.Combine(app.Environment.ContentRootPath,"assistant.json"));
        else await next();
    });
}
app.UseCors("AssistantReact");
using (var scope = app.Services.CreateScope())
{
    var db=scope.ServiceProvider.GetRequiredService<MasterEntities>();
    if(db.Database.IsSqlite()) {
        db.Database.EnsureCreated();
        db.Database.ExecuteSqlRaw("""
        CREATE TABLE IF NOT EXISTS ErrorLogs (
            Id INTEGER PRIMARY KEY AUTOINCREMENT,
            MethodName TEXT NOT NULL, ServiceUrl TEXT NOT NULL,
            ErrorType TEXT NOT NULL, ErrorDetail TEXT NOT NULL,
            CreatedBy INTEGER NULL, CreatedDate TEXT NOT NULL, RequestId TEXT NOT NULL);
        """);
        db.Database.ExecuteSqlRaw("CREATE INDEX IF NOT EXISTS IX_ErrorLogs_CreatedDate ON ErrorLogs (CreatedDate)");
    }
}
app.Use(async (ctx,next) =>
{
    bool Matches(string? value) => value is {Length: >=24} &&
        CryptographicOperations.FixedTimeEquals(Encoding.UTF8.GetBytes(ctx.Request.Headers.Authorization.ToString()),
            Encoding.UTF8.GetBytes("Bearer " + value));
    if(ctx.Request.Path.StartsWithSegments("/api/assistant"))
    {
        if(Matches(key)) ctx.Items["assistant"]="owner";
        else foreach(var account in builder.Configuration.GetSection("PersonalAI:Users").GetChildren())
        {
            if(Matches(account["Key"]) && !string.IsNullOrWhiteSpace(account["Tenant"]) && !string.IsNullOrWhiteSpace(account["User"]))
            {
                ctx.Items["assistant"]=System.Text.Json.JsonSerializer.Serialize(new[]{account["Tenant"],account["User"]});
                break;
            }
        }
    }
    if(!Matches(key) && int.TryParse(ctx.Request.Headers["X-Project-Id"],out var projectId) && projectId>0 &&
       Environment.GetEnvironmentVariable($"PERSONAL_AI_TENANT_{projectId}") is {Length:>0} tenant &&
       tenant==ctx.Request.Headers["X-Tenant"].ToString() &&
       Matches(Environment.GetEnvironmentVariable($"PERSONAL_AI_READER_{projectId}")))
        ctx.Items["scope"]=projectId;
    if (!System.Net.IPAddress.IsLoopback(ctx.Connection.RemoteIpAddress!) ||
        (!Matches(key) && !ctx.Items.ContainsKey("scope") && !ctx.Items.ContainsKey("assistant")))
    {
        ctx.Response.StatusCode = 401;
        await ctx.Response.WriteAsJsonAsync(new Result(false,"Authentication required"));
        return;
    }
    try {
        await next();
        if(ctx.Response.StatusCode>=500)
        {
            try { await ErrorLogWriter.WriteAsync(ctx,"Http"+ctx.Response.StatusCode,"Request failed"); }
            catch(Exception logError) { app.Logger.LogError(logError,"Error log write failed {Id}",ctx.TraceIdentifier); }
        }
    }
    catch (Exception ex)
    {
        var expected = ex is ArgumentException;
        if (!expected) app.Logger.LogError(ex,"Request {Id}",ctx.TraceIdentifier);
        if (!expected) try { await ErrorLogWriter.WriteAsync(ctx,ex.GetType().Name,"Unhandled request failure"); }
            catch(Exception logError) { app.Logger.LogError(logError,"Error log write failed {Id}",ctx.TraceIdentifier); }
        ctx.Response.StatusCode = expected ? 400 : 500;
        await ctx.Response.WriteAsJsonAsync(new Result(false,expected ? ex.Message : "Request failed " + ctx.TraceIdentifier));
    }
});
app.MapControllers();
app.Run();
