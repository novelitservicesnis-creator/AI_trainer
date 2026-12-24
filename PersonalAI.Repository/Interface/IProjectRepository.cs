using PersonalAI.Core.Models;
namespace PersonalAI.Repository.Interface;

public interface IProjectRepository
{
    Project? Find(string name);
    Project Register(string name, string root);
    List<Project> List();
}
