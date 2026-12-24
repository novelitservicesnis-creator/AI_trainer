"""ALEX command-line chat with local Ollama."""

import argparse
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from http.client import HTTPConnection, HTTPException

DEFAULT_MODEL = "qwen3:4b-instruct-2507-q4_K_M"
MODEL_FILE = Path(__file__).with_name("model.txt")
MODEL = (MODEL_FILE.read_text(encoding="utf-8-sig").strip() if MODEL_FILE.exists() else "") or DEFAULT_MODEL


def select_model(choice):
    connection = HTTPConnection("127.0.0.1", 11434, timeout=5)
    try:
        connection.request("GET", "/api/tags")
        names = sorted(row["name"] for row in json.load(connection.getresponse())["models"]
                       if not row.get("remote_host") and not row.get("remote_model"))
    finally:
        connection.close()
    if choice is None:
        print("Current:", MODEL)
        for number, name in enumerate(names, 1):
            print(number, name)
        return
    if choice.isdecimal() and 1 <= int(choice) <= len(names):
        choice = names[int(choice)-1]
    if choice not in names:
        raise ValueError("Unknown local model. Run --models to see available choices.")
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=MODEL_FILE.parent, delete=False) as temp:
        temp.write(choice + "\n")
    Path(temp.name).replace(MODEL_FILE)
    print("Selected:", choice)


def model_memory():
    connection = HTTPConnection("127.0.0.1", 11434, timeout=1)
    try:
        connection.request("GET", "/api/ps")
        for model in json.load(connection.getresponse())["models"]:
            if model["name"] == MODEL:
                size, gpu = model["size"], model["size_vram"]
                if 0 <= gpu <= size:
                    return {"ramBytes": size - gpu, "vramBytes": gpu}
    except (OSError, HTTPException, ValueError, KeyError, TypeError):
        pass
    finally:
        connection.close()
    return {}


def ask(prompt, *, options=None, think=None, usage=None):
    connection = HTTPConnection("127.0.0.1", 11434, timeout=180)
    payload = {"model": MODEL, "prompt": prompt, "stream": False}
    if think is not None:
        payload["think"] = think
    if options:
        payload["options"] = options
    body = json.dumps(payload)
    try:
        connection.request("POST", "/api/generate", body,
                           {"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status == 404:
            raise RuntimeError(f"Model unavailable. Run in CMD: ollama pull {MODEL}")

        data = json.load(response)
        if response.status != 200 or "error" in data:
            raise RuntimeError(data.get("error") or f"Ollama HTTP {response.status}")
        answer = data.get("response", "").strip()
        if not answer:
            raise RuntimeError("Ollama returned an empty answer. Please try again.")
        if usage is not None:
            usage.update(inputTokens=data.get("prompt_eval_count"), outputTokens=data.get("eval_count"))
            for field, key in (("modelMs","total_duration"), ("loadMs","load_duration"),
                               ("promptMs","prompt_eval_duration"), ("generationMs","eval_duration")):
                if isinstance(data.get(key), (int, float)):
                    usage[field] = round(data[key]/1_000_000, 2)
            usage.update(model_memory())
        return answer
    except TimeoutError:
        raise RuntimeError("Ollama timed out. Check the model with ollama ps.")
    except (OSError, HTTPException):
        raise RuntimeError("Cannot reach local Ollama. Start Ollama or run ollama serve.")
    except json.JSONDecodeError:
        raise RuntimeError("Invalid response from Ollama on port 11434.")
    finally:
        connection.close()


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--models", action="store_true", help="List installed Ollama models")
    group.add_argument("--use", metavar="NAME_OR_NUMBER", help="Save the model for future requests")
    args = parser.parse_args()
    if args.models or args.use is not None:
        try:
            return select_model(args.use)
        except (OSError, HTTPException, ValueError, KeyError) as error:
            parser.error(str(error))
    print(f"ALEX | {MODEL} | Type exit to quit.")
    while True:
        prompt = input("You: ").strip()
        if prompt.lower() == "exit":
            break
        if not prompt:
            continue
        try:
            print("ALEX:", ask(prompt))
        except RuntimeError as error:
            print("Error:", error)


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        print()
