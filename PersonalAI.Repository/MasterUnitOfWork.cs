using PersonalAI.Core;
using PersonalAI.Repository.Interface;
using PersonalAI.Repository.Repository;
namespace PersonalAI.Repository;

public class MasterUnitOfWork(MasterEntities entity)
{
    private IProjectRepository? _project;
    public IProjectRepository ProjectRepository => _project ??= new ProjectRepository(entity);
}
