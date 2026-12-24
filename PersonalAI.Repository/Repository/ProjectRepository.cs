using PersonalAI.Core;
using PersonalAI.Core.Models;
using PersonalAI.Repository.Base;
using PersonalAI.Repository.Interface;

namespace PersonalAI.Repository.Repository;

public class ProjectRepository(MasterEntities db) : RepositoryBase<MasterEntities>(db), IProjectRepository
{
    public Project? Find(string name) => DataContext.Projects.SingleOrDefault(p => p.Name == name);
    public List<Project> List() => DataContext.Projects.ToList();
    public Project Register(string name, string root)
    {
        var match = List().Find(p => string.Equals(root,p.Root,StringComparison.OrdinalIgnoreCase));
        if (match != null) return match;
        if (Find(name) != null) throw new ArgumentException("Project name already registered.");
        var project = new Project { Name = name, Root = root };
        DataContext.Add(project);
        DataContext.SaveChanges();
        return project;
    }
}
