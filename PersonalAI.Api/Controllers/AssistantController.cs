using Microsoft.AspNetCore.Mvc;
using System.Diagnostics;
using System.Text.Json;

public record WritingRequest(string? Text,string? Tone="professional",string? Length="medium",bool Explain=false,string? Operation=null,string? Prompt=null,string? Feedback=null,Guid? InteractionId=null,string? Correction=null);

[ApiController]
[Route("api/assistant")]
public class AssistantController : ControllerBase
{
    [HttpPost]
    public async Task<IActionResult> Write([FromBody] WritingRequest input,CancellationToken cancellationToken)
    {
        if(HttpContext.Items["assistant"] is not string identity) return Unauthorized(new Result(false,"Assistant key required"));
        var text=(input.Prompt ?? input.Text)?.Trim();
        var operation=input.Operation;
        if(input.Feedback!=null)
        {
            if(input.InteractionId==null || input.Feedback is not ("approve" or "reject" or "correct") ||
               (input.Feedback=="correct" && (string.IsNullOrWhiteSpace(input.Correction) || input.Correction.Length>12000)))
                return BadRequest(new Result(false,"Invalid feedback"));
        }
        else if(string.IsNullOrWhiteSpace(text) || text.Length>12000 ||
                input.Tone is not ("professional" or "friendly") || input.Length is not ("short" or "medium" or "long") ||
                operation is not (null or "email/generate" or "email/improve" or "email/template" or "english/correct" or "english/rewrite" or "english/suggest"))
            return BadRequest(new Result(false,"Invalid prompt or writing options"));
        var root=Path.GetFullPath(Path.Combine(AppContext.BaseDirectory,"..","..","..",".."));
        var python=Path.Combine(root,"PythonEngine");
        var info=new ProcessStartInfo(Path.Combine(python,".venv","Scripts","python.exe")){
            WorkingDirectory=python,RedirectStandardInput=true,RedirectStandardOutput=true,
            RedirectStandardError=true,UseShellExecute=false,CreateNoWindow=true};
        info.ArgumentList.Add("-B"); info.ArgumentList.Add("writing.py");
        foreach(var name in info.Environment.Keys.Where(k=>k.StartsWith("PERSONAL",StringComparison.OrdinalIgnoreCase)).ToArray())
            info.Environment.Remove(name);
        using var process=Process.Start(info)!;
        using var timeout=CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        timeout.CancelAfter(TimeSpan.FromSeconds(120));
        try {
            await process.StandardInput.WriteLineAsync(JsonSerializer.Serialize(new {operation,text,identity,home=Engine.Home,feedback=input.Feedback,id=input.InteractionId,correction=input.Correction,tone=input.Tone,length=input.Length,explain=input.Explain}));
            process.StandardInput.Close();
            var errors=process.StandardError.ReadToEndAsync();
            var output=await process.StandardOutput.ReadLineAsync(timeout.Token);
            await process.WaitForExitAsync(timeout.Token);
            if(process.ExitCode!=0 || output==null) return StatusCode(503,new Result(false,"Assistant offline"));
            var result=JsonSerializer.Deserialize<JsonElement>(output ?? "{}");
            if(result.TryGetProperty("error",out var error)) return StatusCode(result.GetProperty("status").GetInt32(),new Result(false,error.GetString()!));
            return Ok(new {success=true,data=result});
        } catch(OperationCanceledException) {
            return StatusCode(cancellationToken.IsCancellationRequested ? 499 : 504,new {success=false,message="Request canceled or model timed out."});
        } finally {if(!process.HasExited) process.Kill(true);}
    }
}
