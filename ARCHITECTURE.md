# Architecture
Phase 1.2 supersedes the original storage, retrieval and authorization descriptions below. See [the current architecture and validation report](PHASE_1_2_REPORT.md). The following records the earlier implementation.
PersonalAI.Console (PersonalAI.exe) → ASP.NET Core ProjectController → MasterUnitOfWork.ProjectRepository and Engine → PythonEngine/worker.py. No scanned assembly, MSBuild target, Node module or project script is executed.

The .NET 10 API follows the Bridaltouches controller, profile, DI, EF and repository structure. MasterEntities creates only the engine registry in %LOCALAPPDATA%\PersonalAI\registry.db. AutoMapperConfig maps registered projects to ProjectView. The integer registry ID selects a private data subdirectory per project. This separates indexes, not users. One operator key controls all registered projects.

Engine starts one supervised Python process at a time. The first stdin line is a JSON job. stdout carries progress, Roslyn requests, errors or a result. C# reads hash-checked C# files, creates an in-memory Roslyn compilation and returns symbol metadata on stdin. Worker exit, timeout or cancellation closes the process. Next command starts fresh. Status is in memory, errors persist in errors.log. There is no background scheduler.

Scanner/scan.py discovers manifests. PythonEngine/discovery.py uses SHA-256, Python AST and Tree-sitter JS/TS. SourceCode contains structured evidence, not source dumps. C# semantic binding uses a limited reference set across the root. Ambiguous or external calls can fall back to names. Business rules are conditional return/throw candidates. Endpoint discovery targets MVC HTTP attributes, Python route decorators and common JS router calls. Generic files have limited discovery. Cache reuse is per file, so cross-file symbol changes can require a full reparse. JSON replacement is atomic per artifact, not per scan. Rerun refresh after interruption.

PythonEngine/knowledge.py builds one vector per file from structural terms. MiniLM truncates the vector input at 96 tokens. Qdrant local mode persists in vectors. Full document token matching, endpoint matching and call-name expansion augment vector scores. Chat returns the generated text plus structured evidence. Database references are candidates from DbSet, SQL DDL or approved metadata. Names alone cannot prove runtime behavior. No customer rows, embeddings service, external LLM or fine-tuning are needed.


