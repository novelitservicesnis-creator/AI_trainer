namespace PersonalAI.Core.Models;

public record ErrorLogViewModel(long Id,string MethodName,string ServiceUrl,string ErrorType,
    string ErrorDetail,int? CreatedBy,DateTime CreatedDate,string RequestId);
