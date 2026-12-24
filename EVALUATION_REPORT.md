# Process360 evaluation | 2026-12-21
Source root D:\Psale_V2.0_Improve. Model qwen3:4b-instruct-2507-q4_K_M through local Ollama. Evaluation uses the same model with temperature zero and a 64-token answer limit for each arm. Only the retrieval arm receives the two highest ranked file summaries. Three unique GET routes from different files with method names absent from the route were selected from attributed C# endpoints. Expected answers were also checked in source.

| Route | Expected method | Plain method / path | RAG method / path |
|---|---|---|---|
| /DataScraper | Index | no / no | yes / yes |
| /api/crawler/agent/status | GetAgentStatus | yes / no | yes / yes |
| /api/ApplicationErrorLogs | Get | no / no | yes / yes |

Method accuracy measures presence of the exact case-sensitive method token. Source accuracy measures presence of the whole relative path with normalized separators. Plain Qwen scored 1/3 (33%) method and 0/3 source. RAG scored 3/3 on both metrics. See %LOCALAPPDATA%\PersonalAI\1\Evaluation.json for actual outputs. The small, scanner-derived sample tests route lookup only. It cannot establish general answer accuracy.

Source checks
- Process360Automation/Process360Automation.Web/Controllers/DataScraperController.cs lines 45–47
- Process360Automation/Process360Automation.Web/Controllers/Api/CrawlerAgentApiController.cs lines 84–85
- Process360Sales.Api/Controllers/ApplicationErrorLogsController.cs lines 7–11

An earlier run returned Get without its source path. Exact route prioritization and separate required file and method lines corrected this. The prompt changed for both arms. Baseline errors included invented controller paths and GetApplicationErrorLogs. The ambiguity of VerifyOtpAsync in two repositories prompted exact method and class weighting. A separate chat identified Users and the 60-second limit in Process360Sales.Services/Repository/UserRepository.cs. Line 186 starts the method and line 190 checks expiry. This chat is outside the three-question scores. The route comparison preceded the last non-C# parser refresh and class-ranking adjustment.

