using Microsoft.AspNetCore.Mvc;
using PersonalAI.Repository;

[ApiController]
[Route("api/[controller]")]
public abstract class BaseController(MasterUnitOfWork unit) : ControllerBase
{
    protected MasterUnitOfWork Unit { get; } = unit;
    protected IActionResult Done(object value) => Ok(new Result(true,"OK",value));
}
