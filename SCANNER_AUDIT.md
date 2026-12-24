# Scanner audit | before Phase 1.2 changes

D:\PersonalAI has no Git metadata. PersonalAI.slnx contains the API, Core, Repository and Console. Keep BaseController, MasterEntities (local SQLite registry), MasterUnitOfWork, service injection, AutoMapper and the supervised Python worker. One registered project, Process360 (ID 1). Existing host on loopback 5078. No SQL metadata connection configured in this shell.

## Verified state
- Read the registry and local Qdrant SQLite point counts read-only. %LOCALAPPDATA%\PersonalAI\1 contains two generations. The original vectors store had 1,103 points because its map assigned one document ID per file. The current chunk-vectors store and Index.json have 6,044 points: 4,470 methods, 1,313 types, 261 fallback files. ScanSummary reports 1,103 files, 14 manifests, 332 endpoint and 1,322 rule candidates.
- PythonEngine/discovery.py reuses Scanner/scan.py and Roslyn plus Python AST and Tree-sitter. Hash reuse is per file. A deleted provider can leave stale C# links. Method line spans exist but full bodies are not persisted. Files above 2 MB are skipped. Credentials and build filters are primarily filename based.
- PythonEngine/knowledge.py already combines BM25, dense retrieval, identifier splitting, graph reranking and a second pass. It embeds summaries capped at 64 tokens without explicit windowing. Chat reopens original source, masks literals and clips methods to ranked lines. The source itself is not rewritten. No persisted text snapshot or complete graph, no rule or architecture vectors. Live collection updates and clearing Index.json before completion risk loss of the last working index.
- Earlier natural-language OTP failures came from weak vocabulary overlap, buried checks, ambiguous repository methods and incomplete call links. Exact identifier boosts favor literal matches. RAG_IMPROVEMENT_REPORT.md already documents improvements; compare against the current seven-question improvements using a fresh ten-question baseline.
- SQL metadata query reads four INFORMATION_SCHEMA.COLUMNS fields. Existing import reduces the schema to columns. No catalog keys, modules or dependency tracking. Current one-key loopback authentication cannot isolate tenant readers. Console returns detailed JSON by default.

## Plan
Build isolated version directories and publish via atomic pointer after successful jobs. Extend Roslyn and parser metadata, store sanitized source and graph, version database catalog snapshots, add bounded search and deterministic exhaustive queries. Preserve existing controller/service/repository pattern. Verify on Process360 with local Qwen and isolated lifecycle checks. Do not run scanned code or query business records.

