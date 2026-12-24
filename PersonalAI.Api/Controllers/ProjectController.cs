using AutoMapper;
using Microsoft.AspNetCore.Mvc;
using PersonalAI.Repository;
using PersonalAI.Repository.ViewModel;

public class ProjectController(MasterUnitOfWork unit, Engine engine, IMapper mapper) : BaseController(unit)
{
    int? Scope => HttpContext.Items["scope"] as int?;
    IActionResult Denied() => StatusCode(403,new Result(false,"Outside project scope"));
    [HttpPost("init")]
    public IActionResult Init(Request request)
    {
        if(Scope!=null) return Denied();
        if (string.IsNullOrWhiteSpace(request.Path) || !Path.IsPathFullyQualified(request.Path))
            throw new ArgumentException("Supply an absolute project path.");
        var dir = new DirectoryInfo(request.Path);
        var root = Path.TrimEndingDirectorySeparator(dir.FullName);
        if (!dir.Exists || dir.Parent == null || root.StartsWith(@"\\") ||
            Engine.Home.StartsWith(root + Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase) ||
            root.StartsWith(Engine.Home,StringComparison.OrdinalIgnoreCase))
            throw new ArgumentException("Choose a local project outside the engine data directory.");
        for (var parent = dir; parent != null; parent = parent.Parent)
            if (parent.Attributes.HasFlag(FileAttributes.ReparsePoint)) throw new ArgumentException("Linked roots not allowed.");
        var name = request.Project ?? dir.Name;
        if (string.IsNullOrWhiteSpace(name) || name.Length > 128) throw new ArgumentException("Invalid project name.");
        return Done(mapper.Map<ProjectView>(Unit.ProjectRepository.Register(name,root)));
    }

    [HttpPost("{actionName:regex(^(scan|rescan|index|refresh|rebuild|dbscan|dbrescan|chat|tool|evaluate|health)$)}")]
    public IActionResult Start(string actionName, Request request)
    {
        var project = Unit.ProjectRepository.Find(request.Project ?? "");
        if(Scope!=null && (Scope!=project?.Id || actionName is not ("chat" or "tool"))) return Denied();
        if (project == null && actionName != "health") return NotFound(new Result(false,"Run init first."));
        if (actionName == "chat" && string.IsNullOrWhiteSpace(request.Question)) throw new ArgumentException("Question required.");
        return engine.Start(project,actionName,request) ? Accepted(new Result(true,"Started",engine.Current))
            : Conflict(new Result(false,"Another job is running."));
    }

    [HttpGet("status")]
    public IActionResult Status()
    {
        var projects=Unit.ProjectRepository.List().Where(p=>Scope==null || p.Id==Scope).ToList();
        var job=engine.Current;
        return Done(new {projects=mapper.Map<List<ProjectView>>(projects),knowledge=projects.Select(KnowledgeStore.Status),
            job=Scope==null || projects.Any(p=>p.Name==job?.Project) ? job : null});
    }

    [HttpGet("errors")]
    public IActionResult Errors() => Scope==null ? Done(engine.Errors()) : Denied();

    [HttpPost("cancel/{id:guid}")]
    public IActionResult Cancel(Guid id) => Scope==null ? Done(engine.Cancel(id)) : Denied();

    [HttpGet("{project}/files/{name}")]
    public IActionResult Read(string project,string name)
    {
        var item = Unit.ProjectRepository.Find(project);
        if(Scope!=null && item?.Id!=Scope) return Denied();
        if (item == null || !Engine.Artifacts.Contains(name)) return NotFound(new Result(false,"Unknown artifact"));
        var state=KnowledgeStore.State(item.Id);
        var file=Path.Combine(KnowledgeStore.DirectoryFor(item.Id,name is "Index" or "Evaluation" ? state.Active : state.Pending??state.Active),name+".json");
        return System.IO.File.Exists(file) ? PhysicalFile(file,"application/json") : NotFound(new Result(false,"Run scan first"));
    }
}
