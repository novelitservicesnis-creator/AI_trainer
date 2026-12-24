# Bundled Qwen model

The `OllamaModels` directory contains the local `qwen3:4b-instruct-2507-q4_K_M` manifest and its six required blobs. Its size is 2,497,294,662 bytes. This model is copied from the installed local Ollama store. The files were compared with SHA-256 after copying.

Copy the entire `Deployment\OllamaModels` directory to the Windows server alongside the application deployment. Ollama must be installed separately. Before starting Ollama on the server, set `OLLAMA_MODELS` to the copied directory. Run Ollama under an account that can read the files. Keep Ollama bound to localhost because the Python engine connects to `127.0.0.1:11434`.

For a manual CMD session, assuming the project is copied to `D:\PersonalAI`, run

```bat
set "OLLAMA_MODELS=D:\PersonalAI\Deployment\OllamaModels"
set "OLLAMA_HOST=127.0.0.1:11434"
ollama serve
```

In another CMD window, verify

```bat
ollama list
ollama run qwen3:4b-instruct-2507-q4_K_M "Reply OK"
```

If Ollama is installed as a Windows app, set `OLLAMA_MODELS` in the environment of the account that runs it, then quit and restart Ollama. Changing the variable in one CMD window does not change an already running instance.

`dotnet publish` does not place this model in the API publish folder. Copy this `Deployment` directory as a separate deployment artifact. Python, its virtual environment, and the API publish output are separate requirements.
