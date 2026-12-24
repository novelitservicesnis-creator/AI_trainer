# Windows CMD installation
Use .NET SDK 10, Python 3.12 and local Ollama. The current workspace already has its virtual environment, model files and build. For a clean installation run from D:\PersonalAI.

~~~cmd
cd /d D:\PersonalAI
dotnet restore PersonalAI.slnx
dotnet build PersonalAI.slnx --no-restore
py -3.12 -m venv PythonEngine\.venv
PythonEngine\.venv\Scripts\python -m pip install -r PythonEngine\requirements.txt
PythonEngine\.venv\Scripts\python -c "from sentence_transformers import SentenceTransformer;import os;SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2').save(os.path.join(os.environ['LOCALAPPDATA'],'PersonalAI','MiniLM'))"
ollama list
~~~

If absent, install the model with ollama pull qwen3:4b-instruct-2507-q4_K_M. Downloads require internet during setup. Start Ollama locally before chat. Normal jobs use offline embeddings. Check AutoMapper licensing before deploying.

## Start from CMD
Generate a temporary random key in one CMD window, then start the API as a child so it inherits the same key. Keep this terminal open. Use %i interactively or %%i inside a batch script. Only start one host.

~~~cmd
cd /d D:\PersonalAI
for /f %i in ('python -c "import secrets; print(secrets.token_hex(32))"') do set "PERSONAL_AI_KEY=%i"
start "PersonalAI API" PersonalAI.Api\bin\Debug\net10.0\PersonalAI.Api.exe
set "PATH=D:\PersonalAI\PersonalAI.Console\bin\Debug\net10.0;%PATH%"
PersonalAI.exe health
PersonalAI.exe status
~~~

Wait for the API to listen before running commands. Use Ctrl+C in its window to stop. Build and run from the checkout, since the worker path depends on the Debug or Release folder structure. Keep the registry, generated metadata and logs private. Only register approved local roots. Use a dedicated metadata-only SQL account if SQL access is separately approved.

