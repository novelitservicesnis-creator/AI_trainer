using AutoMapper;
using PersonalAI.Core.Models;
using PersonalAI.Repository.ViewModel;
public class AutoMapperConfig : Profile
{
    public AutoMapperConfig() => CreateMap<Project,ProjectView>();
}
