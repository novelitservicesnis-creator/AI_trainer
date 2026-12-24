using System.Diagnostics;
using System.Text;
using System.Text.Json;
using PersonalAI.Core.Models;

public record Job(Guid Id,string? Project,string Command,string State,string Progress,object? Output = null);

public class Engine(IHostApplicationLifetime lifetime)
{
    public static readonly string Home = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"PersonalAI");
    public static readonly string[] Artifacts = ["Project","Architecture","SourceCode","Dependencies","DatabaseSchema","DatabaseLinks","ApiEndpoints","BusinessRules","ScanSummary","TrainingEvidence","Evaluation","Graph","Relationships","Inventory","CatalogSummary","Index"];
    static readonly string Log = Path.Combine(Home,"errors.log");
    static readonly string Root = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory,"../../../.."));
    readonly object gate = new();
    CancellationTokenSource? stop;
    public volatile Job? Current;
    public string[] Errors() => File.Exists(Log) ? File.ReadLines(Log).TakeLast(50).ToArray() : [];

    public bool Cancel(Guid id)
    {
        lock(gate)
        {
            if (Current?.Id != id || stop == null) return false;
            stop.Cancel();
            return true;
        }
    }

    public bool Start(Project? project,string command,Request request)
    {
        lock(gate)
        {
            if (stop != null) return false;
            stop = CancellationTokenSource.CreateLinkedTokenSource(lifetime.ApplicationStopping);
            Current = new(Guid.NewGuid(),project?.Name,command,"running","Starting");
            _ = Task.Run(async () =>
            {
                using var timeout = new CancellationTokenSource(TimeSpan.FromMinutes(command is "health" or "tool" ? 1 : 30));
                using var linked = CancellationTokenSource.CreateLinkedTokenSource(stop.Token,timeout.Token);
                try
                {
                    using var lease=project==null ? null : new FileStream(Path.Combine(Directory.CreateDirectory(KnowledgeStore.Root(project.Id)).FullName,"job.lock"),FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None);
                    var output = await Run(project,command,request,linked.Token);
                    if(project!=null && command is "scan" or "rescan" or "index" or "dbscan" or "dbrescan" or "rebuild" or "refresh")
                        KnowledgeStore.Publish(project.Id,Current,linked.Token);
                    Current = Current with {State="completed", Progress="Done", Output=output};
                }
                catch(Exception ex)
                {
                    var state = timeout.IsCancellationRequested ? "timeout" : stop.IsCancellationRequested ? "cancelled" : "failed";
                    var frame = new StackTrace(ex,true).GetFrames().FirstOrDefault(f=>f.GetFileLineNumber()>0);
                    var message = ex is ApplicationException ? ex.Message : $"{ex.GetType().Name} {Path.GetFileName(frame?.GetFileName())}:{frame?.GetFileLineNumber()}";
                    Current = Current with {State=state, Progress=message};
                    File.AppendAllText(Log,$"{DateTime.UtcNow:o} {Current.Id} {command} {state} {message}\n");
                }
                finally
                {
                    try { if(project!=null) KnowledgeStore.Record(project.Id,Current); }
                    finally { lock(gate) { stop.Dispose(); stop=null; } }
                }
            });
            return true;
        }
    }

    async Task<object> Run(Project? project,string command,Request request,CancellationToken token)
    {
        var id=project?.Id ?? 0;
        var state=KnowledgeStore.State(id);
        var active=KnowledgeStore.DirectoryFor(id,state.Active);
        var previous=KnowledgeStore.DirectoryFor(id,state.Pending??state.Active);
        var writing=command is "scan" or "rescan" or "index" or "dbscan" or "dbrescan" or "rebuild" or "refresh";
        var dir=writing ? KnowledgeStore.DirectoryFor(id,Current!.Id.ToString()) : active;
        Directory.CreateDirectory(dir);
        if (command is "dbscan" or "dbrescan" or "refresh" or "rebuild" && request.Import == null &&
            Environment.GetEnvironmentVariable($"PERSONAL_AI_SQL_{id}") is string sql)
        {
            Current=Current! with { Progress="Reading SQL Server metadata" };
            await Schema.Read(sql,dir,token);
        }
        var python = Path.Combine(Root,"PythonEngine");
        var info = new ProcessStartInfo(Path.Combine(python,".venv","Scripts","python.exe"))
        {
            WorkingDirectory=python, UseShellExecute=false, CreateNoWindow=true,
            RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true,
            StandardInputEncoding=new UTF8Encoding(false), StandardOutputEncoding=Encoding.UTF8
        };
        foreach (var arg in new[]{"-B","-u","-X","utf8","worker.py"}) info.ArgumentList.Add(arg);
        foreach(var name in info.Environment.Keys.Where(k=>k.StartsWith("PERSONAL_AI_")).ToList()) info.Environment.Remove(name);
        info.Environment["HF_HUB_OFFLINE"]="1";
        info.Environment["HF_HUB_DISABLE_TELEMETRY"]="1";
        info.Environment["ANONYMIZED_TELEMETRY"]="False";
        using var proc = Process.Start(info)!;
        using var reg = token.Register(()=> { try { if(!proc.HasExited) proc.Kill(true); } catch(InvalidOperationException) {} });
        var stderr = proc.StandardError.ReadToEndAsync();
        try
        {
            await proc.StandardInput.WriteLineAsync(JsonSerializer.Serialize(new { command,dir,id,active,previous,root=project?.Root,project=project?.Name,question=request.Question,importFile=request.Import,
                tool=request.Tool,query=request.Query,offset=request.Offset,limit=request.Limit,modelPath=Path.Combine(Home,"MiniLM") }));
            object? result = null;
            while(await proc.StandardOutput.ReadLineAsync(token) is string line)
            {
                var msg = JsonSerializer.Deserialize<JsonElement>(line);
                if(msg.TryGetProperty("progress",out var progress)) Current = Current! with { Progress=progress.GetString()! };
                if(msg.TryGetProperty("error",out var error)) throw new ApplicationException(error.GetString());
                if(msg.TryGetProperty("roslyn",out var paths))
                {
                    var output = Analyzer.Analyze(project!.Root,paths,token);
                    await proc.StandardInput.WriteLineAsync(JsonSerializer.Serialize(output));
                }
                if(msg.TryGetProperty("result",out var value)) result=value;
            }
            await proc.WaitForExitAsync(token);
            var err = await stderr;
            if(proc.ExitCode != 0 || result == null)
            {
                var location = err.Split('\n').LastOrDefault(s=>s.Contains("line "))?.Trim();
                throw new ApplicationException($"worker.py exited {proc.ExitCode} {location}");
            }
            return result;
        }
        finally { if(!proc.HasExited) proc.Kill(true); }
    }
}
