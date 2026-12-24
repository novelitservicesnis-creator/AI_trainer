using System.Text.Json;
using PersonalAI.Core.Models;

public record KnowledgeState(string? Active=null,string? Pending=null,DateTime? Published=null);

public static class KnowledgeStore
{
    public static string Root(int id) => Path.Combine(Engine.Home,id.ToString());
    static string Pointer(int id) => Path.Combine(Root(id),"State.json");
    public static KnowledgeState State(int id) => File.Exists(Pointer(id))
        ? JsonSerializer.Deserialize<KnowledgeState>(File.ReadAllText(Pointer(id)))! : new();
    public static string DirectoryFor(int id,string? version) =>
        version==null ? Root(id) : Path.Combine(Root(id),"versions",Guid.Parse(version).ToString("N"));

    static object? Summary(string directory,string name)
    {
        var path=Path.Combine(directory,name+".json");
        return File.Exists(path) ? JsonSerializer.Deserialize<JsonElement>(File.ReadAllText(path)) : null;
    }

    public static object Status(Project project)
    {
        var state=State(project.Id);
        var dir=DirectoryFor(project.Id,state.Pending??state.Active);
        return new {project.Id,project.Name,state,scan=Summary(dir,"ScanSummary"),
            database=Summary(dir,"CatalogSummary"),
            index=Summary(DirectoryFor(project.Id,state.Active),"Index")};
    }

    public static void Publish(int id,Job job,CancellationToken token)
    {
        var previous=State(id);
        string version=job.Id.ToString("N");
        var active=job.Command is "index" or "refresh" or "rebuild";
        var dir=DirectoryFor(id,version);
        if(active && !File.Exists(Path.Combine(dir,"Index.json")))
            throw new ApplicationException("New index not ready");
        var updated=active ? new KnowledgeState(version,null,DateTime.UtcNow) : previous with { Pending=version };
        var temp=Pointer(id)+"."+version;
        File.WriteAllText(temp,JsonSerializer.Serialize(updated));
        token.ThrowIfCancellationRequested();
        File.Move(temp,Pointer(id),true);
    }

    public static void Record(int id,Job job)
    {
        var line=JsonSerializer.Serialize(new {time=DateTime.UtcNow,job.Id,job.Command,job.State,job.Progress});
        File.AppendAllText(Path.Combine(Root(id),"History.jsonl"),line+Environment.NewLine);
    }
}
