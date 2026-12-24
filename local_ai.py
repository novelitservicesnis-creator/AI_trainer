"""Send questions directly to the local Ollama server."""
import json
from http.client import HTTPConnection

MODEL = "dagbs/qwen2.5-coder-7b-instruct-abliterated:latest"


def request(path, payload=None):
    connection = HTTPConnection("127.0.0.1", 11434, timeout=300 if payload else 5)
    try:
        body = json.dumps(payload) if payload else None
        connection.request("POST" if payload else "GET", path, body,
                           {"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Ollama returned HTTP {response.status}")
        return json.load(response)
    finally:
        connection.close()


def ask(question):
    result = request("/api/generate", {
        "model": MODEL, "prompt": question, "stream": False,
        "options": {"num_ctx": 4096, "num_predict": 512, "temperature": 0},
    })
    answer = result["response"].strip()
    if not answer:
        raise RuntimeError("Ollama returned no answer")
    return answer


if __name__ == "__main__":
    print(ask(input("Question: ")))
