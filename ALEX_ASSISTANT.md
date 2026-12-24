# ALEX assistant

Use a separate random bearer key per tenant and user. The owner key has full project access and a single shared history. Keep it out of React. PersonalAI listens on loopback. Configure keys in the API process environment before launch. Use unique ASCII user and tenant IDs. Replace the example identifiers. The commands assume PERSONAL_AI_KEY and ALEX_USER_KEY already hold different private random values of at least 24 characters.

```bat
cd /d D:\PersonalAI\PersonalAI.Api
set "ASPNETCORE_ENVIRONMENT=Development"
set "PERSONAL_AI_PORT=5097"
set "PersonalAI__Users__0__Tenant=tenant1"
set "PersonalAI__Users__0__User=user1"
set "PersonalAI__Users__0__Key=%ALEX_USER_KEY%"
dotnet run --no-launch-profile -c Assistant
```

Use subsequent array indices for other accounts. Open http://localhost:5097/swagger/index.html in Development. Choose Authorize, enter the user key, select POST /api/assistant and Try it out. In another CMD with the same ALEX_USER_KEY use the following commands.

```bat
set "URL=http://localhost:5097/api/assistant"
curl.exe -sS "%URL%" -H "Authorization: Bearer %ALEX_USER_KEY%" -H "Content-Type: application/json" -d "{\"prompt\":\"Fix the grammar: She dont likes apples.\"}"
curl.exe -sS "%URL%" -H "Authorization: Bearer %ALEX_USER_KEY%" -H "Content-Type: application/json" -d "{\"prompt\":\"Write a professional welcome email to {{FirstName}}. No signature.\"}"
set "ID=replace-with-data.interactionId"
curl.exe -sS "%URL%" -H "Authorization: Bearer %ALEX_USER_KEY%" -H "Content-Type: application/json" -d "{\"interactionId\":\"%ID%\",\"feedback\":\"correct\",\"correction\":\"She does not like apples.\"}"
```

Alternatively use approve or reject without correction. Latest feedback wins. A live response was

```json
{"success":true,"data":{"interactionId":"2c0b4ed5-9398-43c1-9a9f-e95acff20331","text":"She doesn't like apples.","model":"qwen3:4b-instruct-2507-q4_K_M","source":"model"}}
```

Prompt or legacy text accepts up to 12000 characters. Optional tone is professional or friendly. Length is short, medium or long. Existing operation hints work on this single route. Old writing URLs are retired. A 4096 token model context may truncate long inputs. Each request is independent. Up to 100 recent approvals or corrections with matching options are considered for exact reuse or one similar style example. Review exports manually before any training. SQLite plaintext is under %LOCALAPPDATA%\PersonalAI\Assistant. Restrict Windows profile access. There is no automatic expiration.

```bat
cd /d D:\PersonalAI
PythonEngine\.venv\Scripts\python.exe -B PythonEngine\writing.py --export-verified tenant1 user1
```

## Live evaluation

Local HTTP requests used the existing Qwen3 4B model without thinking. Initial 100 requests took 280.48 s, median 2.03 s, p95 4.43 s, maximum 11.71 s. Initial scores were 23/40 grammar, 20/20 sentence, 0/30 template and 10/10 email edits. Revised proofreading instructions and signature removal yielded 40/40 grammar and 30/30 template on replay in 229.64 s, median 2.21 s, p95 5.52 s, maximum 6.85 s. Peak sampled Ollama model allocation was 3,186,108,660 bytes. This excludes other system memory. Ollama reported CPU execution.

These were numbered variations of four grammar patterns, a report request, meeting confirmation and invoice reminder. Checks required expected corrected wording or key terms, digits, applicable tags, politeness for rewrites, final punctuation and no thinking marker. The combined 100/100 automated result includes 30 unchanged first-run results. It cannot establish 95% human acceptability. Sample templates for meetings 20 and 40 used one sentence instead of two and interpreted IDs as scheduling information. Use diverse independently reviewed examples next.

Build passed with zero warnings and errors using dotnet build PersonalAI.Api -c Assistant -p:NuGetAudit=false. Swagger UI and JSON returned 200. Empty request returned 400. Foreign user and tenant feedback returned 404. Approved reuse survived process restart. Correction, rejection and verified export passed. Tests used a Python HTTP client. Interactive Swagger submission, CMD curl, project regression suites and timeout behavior were not exercised.
