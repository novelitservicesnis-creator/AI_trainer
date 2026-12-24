# PersonalAI Phase 1
For Phase 1.2 use [the upgrade report](PHASE_1_2_REPORT.md) and [the scanner audit](SCANNER_AUDIT.md). Scan commands stage snapshots. Index, refresh and rebuild publish them. Normal chat reads the active snapshot. Add --verbose for diagnostics.
Local code discovery and evidence-backed Qwen chat. See [Installation](INSTALLATION.md) to start the .NET API and set PATH in Windows CMD.

~~~cmd
PersonalAI.exe init --path "D:\Psale_V2.0_Improve" --project Process360
PersonalAI.exe scan --project Process360
PersonalAI.exe dbscan --project Process360
PersonalAI.exe index --project Process360
PersonalAI.exe chat --project Process360
PersonalAI.exe refresh --project Process360
PersonalAI.exe evaluate --project Process360
PersonalAI.exe status
PersonalAI.exe errors
~~~

Type exit to end chat. Use --question "..." for one answer. Use cancel --id GUID to stop a running job. For a new project, init --path "D:\YourFolder" defaults to YourFolder. Refresh combines scan and index. Optional dbscan --import "D:\YourFolder\schema.json" accepts an approved schema export. The registry and generated files stay under %LOCALAPPDATA%\PersonalAI outside the target.

The original standalone discovery command still works with py -3 -I Scanner\scan.py "D:\Psale_V2.0_Improve" --name Process360 --out Process360.json. It requires a fresh output filename outside the source tree. The .NET console now communicates exclusively with the API. Legacy api.py and ALEX/main.py remain separate entry points.

[Analysis](PHASE1_ANALYSIS.md) · [Architecture](ARCHITECTURE.md) · [API](API_DOCUMENTATION.md) · [Status](IMPLEMENTATION_STATUS.md) · [Evaluation](EVALUATION_REPORT.md)

