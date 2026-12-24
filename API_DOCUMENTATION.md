# Local REST API
## Phase 1.2 additions
The operator uses PERSONAL_AI_KEY. For one project-scoped tenant reader, set PERSONAL_AI_TENANT_1 and a separate random PERSONAL_AI_READER_1 of at least 24 characters on the server. Replace 1 with the registered project ID. The reader sends that bearer key plus X-Project-Id and X-Tenant. Use distinct secrets for every reader. The operator is trusted across all projects. A reader can ask questions, run read-only tools, view authorized artifacts and see status for that project. It cannot register projects, start scans, cancel jobs or read global errors.

POST rescan, dbrescan and rebuild accept the same project body as scan. Scan and database commands stage a version. Index publishes the staged data. Refresh and rebuild publish in one operation. GET status includes active and pending versions, scan counts, catalog changes and vector counts. Additional artifact names include Graph, Inventory, Index and CatalogSummary.

POST tool accepts a project, tool name, query string, offset and limit. Limits default to 50 and cap at 500. Follow nextOffset for subsequent pages. For example

~~~json
{"project":"Process360","tool":"FindMethod","query":"VerifyOtp","offset":0,"limit":20}
~~~

The tools are ListFiles, SearchCode, ReadFile, FindReferences, FindMethod, GetMethodImplementation, GetDependencies, GetDatabaseSchema and SearchDatabaseObjects. ReadFile uses a snapshot-relative path. Offset counts lines starting at zero. FindReferences reports text occurrences. Graph edges carry separate confidence labels. Tool jobs time out after one minute. The Python search loop has an additional 15-second bound. Cancellation is cooperative in C# and terminates the Python process.

The optional PERSONAL_AI_PORT setting changes the loopback port for both host and console. The default remains 5078.
Base URL http://127.0.0.1:5078/api/project/ . Every request requires Authorization Bearer followed by the PERSONAL_AI_KEY value. Send JSON with Content-Type application/json. Successful control responses contain success, message and data. Job submission returns HTTP 202. Poll GET status and match data.job.id. Completed jobs expose data.job.output. Failed, timeout and cancelled jobs expose progress. One active job maximum. Running another job replaces the previous status.

| Verb | Relative path | Body or result |
|---|---|---|
| POST | init | {"path":"D:\\Psale_V2.0_Improve","project":"Process360"} . Omit project to use folder name. |
| POST | scan | {"project":"Process360"} generates eight JSON files |
| POST | dbscan | Same body for source schema. Optional import field is an absolute JSON path inside the registered root. |
| POST | index | Same project body, builds local vectors |
| POST | refresh | Same project body, rescans and indexes changes |
| POST | chat | {"project":"Process360","question":"Where is VerifyOtpAsync defined?"} |
| POST | evaluate | Project body. Runs up to three route comparisons. |
| POST | health | {} checks Python, dependencies, model files and Ollama tags |
| GET | status | Projects and current or last job |
| GET | errors | Last 50 job error log lines |
| POST | cancel/{id} | {} returns cancellation request accepted flag |
| GET | {project}/files/{name} | Raw JSON. Name without extension. |

Files are Project, Architecture, SourceCode, DatabaseSchema, Dependencies, ApiEndpoints, BusinessRules, ScanSummary and, after evaluation, Evaluation. Unauthorized access returns 401. Invalid inputs, missing resources and busy engine return 400, 404 and 409 respectively. Jobs time out after 30 minutes, health after one minute.

## Database input
Import format example
~~~json
{"tables":[{"schema":"dbo","name":"Example","columns":[{"name":"Id","type":"int"}]}]}
~~~
Flat columns arrays with schema, table, column and type are supported. Do not use exports with records. For optional SQL Server extraction, set PERSONAL_AI_SQL_1 on the API process for registry ID 1, substituting the correct ID. Use a metadata-only connection. A dbscan without import then reads INFORMATION_SCHEMA.COLUMNS with ApplicationIntent ReadOnly. This setting alone does not enforce database permissions. No schema changes or record queries. Without configuration, dbscan uses scan metadata and preserves previously imported columns. Run index after changes.

