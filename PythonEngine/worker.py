"""One supervised job. stdout is reserved for the JSON-lines protocol."""
import json
import sys
import traceback
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.append(str(BASE))
from ALEX.main import MODEL
from Scanner.scan import discover, SKIP, LANG, MARKERS


def send(**message):
    print(json.dumps(message, ensure_ascii=True), flush=True)


def save(folder, name, value):
    path = folder / (name + ".json")
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf8")
    temp.replace(path)


def load(folder, name, default=None):
    path = folder / (name + ".json")
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else default


def run(job):
    cmd = job["command"]
    folder = Path(job["dir"])
    if cmd == "health":
        from http.client import HTTPConnection
        from importlib.metadata import version
        server = HTTPConnection("127.0.0.1", 11434, timeout=5)
        server.request("GET", "/api/tags")
        models = json.load(server.getresponse())["models"]
        return dict(python=sys.version.split()[0], ollama=True, model=MODEL,
                    installed=any(m["name"] == MODEL for m in models),
                    packages={k: version(k) for k in ("sentence-transformers","qdrant-client","tree-sitter")},
                    embeddings=(folder.parent/"MiniLM/model.safetensors").exists())
    from snapshot import process
    return process(job)

if __name__ == "__main__":
    sys.modules["worker"] = sys.modules[__name__]
    try:
        send(result=run(json.loads(input())))
    except Exception as exc:
        frame = traceback.extract_tb(exc.__traceback__)[-1]
        detail = str(exc)[:180] if isinstance(exc, (RuntimeError, FileNotFoundError, ImportError)) else "Check input and installation."
        send(error=f"{Path(frame.filename).name}:{frame.lineno} {type(exc).__name__}: {detail}")
        sys.exit(1)

