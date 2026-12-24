# Process360 retrieval and answer evaluation

## Scope and method
Target D:\Psale_V2.0_Improve. The reference is the local checked-out source, including existing uncommitted edits. No project code was run. All 1,103 input hashes matched after scanning. No live data, customer records or fine-tuning.

Both runs used local Ollama qwen3:4b-instruct-2507-q4_K_M at temperature zero, all-MiniLM-L6-v2 and embedded Qdrant. Each run asked all seven questions individually through the existing Python retrieval and answer functions with one loaded model. These are warm pipeline timings including generation, rounded to seconds, excluding initial model loading and REST overhead. The baseline used the original prompt and 320-token maximum. The revised prompt requests shorter, grounded answers with a 210-token maximum. Results measure the combined changes, not the independent effect of any one technique.

## Root causes and changes
- The old index gave every file a single embedding, truncated to 96 tokens. Method names late in a file and conditions were often missing. The new index contains 4,470 method, 1,313 type and 261 fallback chunks. Embeddings summarize each chunk with a 64-token limit. The hash-checked original source provides full spans on demand. Comments and string literals are masked. Large methods supply prioritized lines, so missing branches remain possible.
- Keyword overlap did not distinguish a common word like user from a more discriminating term like permission. The new scorer combines corpus-weighted BM25, vector cosine, identifier splitting, prefix matching, expansion, implementation and route weights, and graph reranking. It can retry using provisional symbol names and related terminology. Scores are ranking signals, not probabilities.
- The old graph discarded target identity. The new graph prefers Roslyn implementation symbols and matches declared interface, method and signature when binding is incomplete. Unique same-owner calls supplement it. Shared interfaces can still have multiple candidates. The graph contained 1,534 directed edges. No synthetic service layer is inserted where a controller directly uses a repository.
- The old prompt listed names, calls and four conditions without source. Revised evidence includes method ranges, parameters, return types, operations, references, and source line excerpts. Diagnostics include exact supplied code context, attempts, BM25, cosine, combined scores, timing and dependency targets. Keep these diagnostics private.
- The separate chunk-vectors directory preserves the old file-vector store. Refresh updates changed chunks. The project ID still selects the storage directory.

## Scoring
Retrieval requires the reference implementation files named below to appear together in the returned evidence, using the original five-file limit and the revised maximum of four chunks. Answer grading is manual against source. A pass requires the main requested behavior or location with no materially wrong conclusion. Partial means useful but incomplete or mixed with unsupported claims. Unknown or wrong outcomes fail. This is a small, non-blind debugging set, not a general accuracy estimate.

**Required files retrieved: 1/7 before, 7/7 after. Answer passes: 1/7 before, 5/7 after final safeguards.** Two broad workflows remain partial. The rating is for the user-visible answer including source-derived fields, not raw model accuracy.

| Question | Before top file | Revised top file | Top score | Before / after seconds | Retrieval seconds | Attempts | Answer before → after |
|---|---|---|---:|---:|---:|---:|---|
| How does Process360 verify login OTP? | login.tsx | SecurityController.cs | 62.978 | 3 / 78 | 0.669 | 2 | Fail → Pass |
| What is the OTP expiration time? | whatsAppExecutionHistory.tsx | UserRepository.cs | 51.73 | 26 / 45 | 1.183 | 2 | Fail → Pass |
| How does the application check user permissions? | User.ts | RolePermissionRepository.cs | 47.195 | 14 / 24 | 0.688 | 2 | Fail → Pass |
| Where is GetAllLeads implemented? | LeadRepository.cs | LeadRepository.cs | 68.94 | 21 / 36 | 0.665 | 2 | Pass → Pass |
| Explain the complete login workflow. | login.tsx | SecurityController.cs | 53.186 | 64 / 74 | 0.893 | 1 | Partial → Partial |
| Explain the email validation engine. | EmailValidationSource.cs | EmailValidationJobHandler.cs | 76.774 | 53 / 81 | 0.787 | 2 | Partial → Partial |
| How are tenant permissions handled? | Tenant.cs | RolePermissionRepository.cs | 40.091 | 16 / 23 | 0.735 | 2 | Fail → Pass |

Only the lead location met the complete file-set criterion before the changes. For OTP expiry, the older result contained an alternative OTP repository but missed the implementation called by the login controller. All seven returned their required files in the revised run. Baseline answers to both OTP questions and the permission questions were unknown. The original login answer named input checks but could not connect them to verification. The original email answer described a small validation rule only.

The paired run took 197 seconds before and 361 seconds after in aggregate. Median per-question time rose from 21 to 45 seconds. The source-backed prompts cost additional CPU inference time. Retrieval itself took 0.67–1.18 seconds per question after rounding. The comparison is not a controlled speed benchmark. Top scores are from the last retrieval pass. A cosine value of zero in diagnostics can mean no contribution from Qdrant's top 100, not a measured zero similarity. The scores also include graph and lexical boosts.

A separate authenticated REST chat for GetAllLeads returned LeadRepository.cs:177 first, score 68.94 and BM25 9.848. It took 1.131 seconds for retrieval, 15.427 seconds for model generation and 34.238 seconds overall including worker/model startup. The response included 1,648 characters of source context. Exact location answers now display scanned signatures rather than unsupported model descriptions of routes or parameter validation.

## Follow-up checks and remaining errors
The paired timing table covers the live seven-question rerun, before the last output safeguards. The source lookup, route and join formatting were subsequently checked using captured model replies with new retrieval. GetAllLeads was independently asked again through REST. The email question was regenerated with component-specific instructions. These additional checks are outside the paired timing totals.

- OTP verification and expiration passed for the main path. The answer identified the controller, repository, 60-second check and replacement of the code. It did not enumerate every failure branch.
- Permission answers are scoped to the demonstrated dashboard path. The structured output includes the role join. Tenant ID is part of the predicate, not proof of system-wide isolation.
- GetAllLeads initially named the correct repository but guessed a route and called tenant input validated. Final location output lists the real declarations and parameter types without those claims.
- Complete login improved from missing the verification endpoint to linking both endpoints and the user repository. It omitted the fixed-code branch and some challenge and failure details. The guessed shortened route was removed in favor of scanner metadata. Partial.
- The first email answer conflated the monitor with the handler and inferred an unsupported maximum interval. The final separate run described eligible leads, cached results, waiting-for-bounce processing and send-result updates. It still did not explain all classification and retry conditions. A generated claim of no external calls contradicted source and was blocked by a final output filter. Partial.

## Source checks

All paths below are relative to the target root.

1. Login OTP needs Process360Sales.Api/Controllers/SecurityController.cs:444–476 and Process360Sales.Services/Repository/UserRepository.cs:186–196. The controller passes email and OTP to the repository. The repository checks the email lookup, code, timestamp and expiry, replaces the used code and saves. The controller rejects an invalid or inactive user. Master-table access has separate challenge conditions.
2. Expiration needs UserRepository.cs:190. A missing timestamp or generated UTC time plus 60 seconds earlier than current UTC fails. OtpRepository.cs:44 independently uses AddMinutes(1). Neither establishes that it overrides the other.
3. User permission requires Process360Sales.Api/Service/Dashboard/DashboardDataService.cs:335–338 and Process360Sales.Services/Repository/RolePermissionRepository.cs:14–25. The team-view example supplies a permission key. Users join to RolePermissions by role name and must match ID, tenant, active flag and key. AnyAsync returns existence.
4. Location needs Process360Sales.Services/Repository/LeadRepository.cs:177–183. The tenant-filtered query includes Company and uses AsNoTracking. Process360Sales.Api/Controllers/LeadApiController.cs:38–47 calls it. Process360Sales.Services/Repository/CampaignListDetailRepository.cs:97 implements a distinct campaign-list overload. The React wrapper is process360sales.react/src/api/campaignService.ts:90.
5. Full login needs the API SecurityController.cs:310–376,444–476 and UserRepository.cs:119–147,186–196. Normal login checks input, credentials and lock state, updates the OTP and sends mail unless using the fixed-code branch. OTP verification is a separate request. Test-user login is an alternate branch. Returning user data and a scoped token does not prove universal authentication.
6. Email validation needs Process360Automation/Process360Automation.Worker/Services/EmailValidationJobHandler.cs:41–174,375–425 and EmailValidationMonitorService.cs:40–60,78–153,177–231. The handler fetches eligible leads, handles reuse, prepares and sends messages, then records results. The monitor checks due attempts, reads bounces, classifies outcomes, persists changes and calls the lead-update API.
7. Tenant permission needs RolePermissionRepository.cs:14–25. The predicate includes tenant ID, user ID, active state and key with a role-name join. This does not demonstrate global tenant enforcement or a tenant-specific permission table.

## Verification and limits

- dotnet build PersonalAI.slnx -c Release --no-restore returned 0 warnings and 0 errors. PythonEngine\.venv\Scripts\python -m pip check returned no broken requirements. Local API health identified Python 3.12.10, Sentence Transformers 5.1.2, Qdrant client 1.16.2 and the requested installed model.
- Used an isolated Release host on loopback 5089 for scan, index, health and API verification. The existing Debug host on 5078 was left running. Restart it with the rebuilt .NET assembly before the next scan. A stale host cannot produce the new Roslyn metadata for changed files.
- The seven-question comparison called the live search and answer functions from an in-memory harness. No test files were added. Generated answers and rankings were inspected against the source. Follow-up formatting checks used captured Qwen text with refreshed retrieval. Structured citations, joined fields and route metadata come from source rather than generator predictions.
- First revision problems included invented OTP override behavior, a truncated login flow, irrelevant tenant dropdown results, a guessed HTTP path and an unsupported assertion about controller validation. Follow-up changes emphasized graph neighbors, sibling actions in the leading component, exact declarations and source-derived endpoints. A partial-symbol regression was corrected by prioritizing short prefix completions. A lexical-only unrelated query returned no evidence.
- File:line in the answer is the start of the declaration span including attributes. The numbered snippets show exact operation lines. Semantic retrieval only sees summaries. Branch selection, plural stemming, heuristic link resolution and context clipping are imperfect. A high score does not establish runtime behavior. No automated check proves every generated statement. Review supplied source for important decisions. Source code and identifiers can be sensitive even with strings masked.
- No user or tenant security guarantee was inferred from these static checks. The existing local key still protects the API. No database connections to the target, no external inference, no fine-tuning.

## Files changed
PersonalAI.Api/Program.cs (optional local validation port), PersonalAI.Api/Service/Analyzer.cs, PythonEngine/discovery.py, PythonEngine/knowledge.py and this report. Artifacts are in %LOCALAPPDATA%\PersonalAI\1. Existing Evaluation.json is for the earlier three-route benchmark, not this evaluation.

