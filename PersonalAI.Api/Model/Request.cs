public record Request(string? Project, string? Path, string? Question, string? Import,
    string? Tool=null,string? Query=null,int Offset=0,int Limit=50);
public record Result(bool Success, string Message, object? Data = null);
