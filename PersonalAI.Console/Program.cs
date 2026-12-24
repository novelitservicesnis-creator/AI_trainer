using System.Net.Http.Json;
using System.Text.Json;

string? Option(string key) => Array.IndexOf(args,key) is int i && i>=0 && i+1<args.Length ? args[i+1] : null;
var command=args.FirstOrDefault();
if(command is not ("init" or "scan" or "rescan" or "dbscan" or "dbrescan" or "rebuild" or "tool" or "index" or "refresh" or "evaluate" or "chat" or "status" or "errors" or "cancel" or "health"))
{
    Console.WriteLine("init --path DIR [--project NAME] | scan/rescan/dbscan/dbrescan/index/rebuild/refresh/chat/evaluate --project NAME [--verbose] | tool --project NAME --tool NAME --query TEXT | health/status/errors | cancel --id GUID");
    return 1;
}
using var client = new HttpClient(new HttpClientHandler {AllowAutoRedirect=false,UseProxy=false}) {BaseAddress=new Uri("http://127.0.0.1:5078/api/project/")};
client.DefaultRequestHeaders.Authorization=new("Bearer",Environment.GetEnvironmentVariable("PERSONAL_AI_KEY"));
if(int.TryParse(Environment.GetEnvironmentVariable("PERSONAL_AI_PORT"),out var port))
    client.BaseAddress=new Uri($"http://127.0.0.1:{port}/api/project/");
foreach(var (name,key) in new[]{("X-Project-Id","PERSONAL_AI_PROJECT_ID"),("X-Tenant","PERSONAL_AI_TENANT")})
    if(Environment.GetEnvironmentVariable(key) is string value) client.DefaultRequestHeaders.Add(name,value);
async Task<JsonElement> Call(string route,object? body=null)
{
    using var response=body==null ? await client.GetAsync(route) : await client.PostAsJsonAsync(route,body);
    var value=await response.Content.ReadFromJsonAsync<JsonElement>();
    if(!response.IsSuccessStatusCode) throw new InvalidOperationException(value.ToString());
    return value.GetProperty("data");
}
try
{
    while(true)
    {
        var question=Option("--question");
        bool interactive=command=="chat" && question==null;
        if(interactive)
        {
            Console.Write("You: ");
            question=Console.ReadLine();
            if(question==null || question.Trim().Equals("exit",StringComparison.OrdinalIgnoreCase)) break;
            if(string.IsNullOrWhiteSpace(question)) continue;
        }
        var result=command switch
        {
            "status" or "errors"=>await Call(command),
            "cancel"=>await Call("cancel/"+Guid.Parse(Option("--id") ?? ""),new {}),
            _=>await Call(command,new {project=Option("--project"),path=Option("--path"),import=Option("--import"),question,
                tool=Option("--tool"),query=Option("--query"),offset=int.Parse(Option("--offset")??"0"),limit=int.Parse(Option("--limit")??"50")})
        };
        if(command is not ("init" or "status" or "errors" or "cancel"))
        {
            var id=result.GetProperty("id").GetGuid();
            string? progress=null;
            while(result.GetProperty("state").GetString()=="running")
            {
                if(progress!=result.GetProperty("progress").GetString())
                {
                    progress=result.GetProperty("progress").GetString();
                    Console.Error.WriteLine($"{id} {progress}");
                }
                await Task.Delay(700);
                result=(await Call("status")).GetProperty("job");
                if(result.GetProperty("id").GetGuid()!=id) throw new Exception("Job superseded. Check status.");
            }
            if(result.GetProperty("state").GetString()!="completed") throw new Exception(result.ToString());
            result=result.GetProperty("output");
        }
        if(command=="chat" && !args.Contains("--verbose")) Console.WriteLine(result.GetProperty("answer").GetString());
        else Console.WriteLine(JsonSerializer.Serialize(result,new JsonSerializerOptions {WriteIndented=true,Encoder=System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping}));
        if(!interactive) break;
    }
    return 0;
}
catch(Exception ex) { Console.Error.WriteLine(ex.Message); return 1; }
