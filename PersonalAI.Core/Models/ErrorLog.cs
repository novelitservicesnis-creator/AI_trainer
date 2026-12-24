namespace PersonalAI.Core.Models;

public class ErrorLog
{
    public long Id { get; set; }
    public required string MethodName { get; set; }
    public required string ServiceUrl { get; set; }
    public required string ErrorType { get; set; }
    public required string ErrorDetail { get; set; }
    public int? CreatedBy { get; set; }
    public DateTime CreatedDate { get; set; } = DateTime.UtcNow;
    public required string RequestId { get; set; }
}
