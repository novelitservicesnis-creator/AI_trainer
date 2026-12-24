using Microsoft.EntityFrameworkCore;
namespace PersonalAI.Repository.Base;

public abstract class RepositoryBase<T>(T context) where T : DbContext
{
    protected T DataContext { get; } = context;
}
