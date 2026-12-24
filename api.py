"""Laptop-only API. Run with python api.py."""
import os
import secrets
from http.client import HTTPException as ConnectionErrorHTTP

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field

from local_ai import MODEL, ask, request

PROJECT = "Process360"
KEY = os.environ.get("PERSONAL_AI_KEY")


def authorize(authorization: str = Header(""), x_project: str = Header("")):
    if not KEY or not secrets.compare_digest(authorization.encode(), f"Bearer {KEY}".encode()):
        raise HTTPException(401, "Valid local key required")
    if x_project != PROJECT:
        raise HTTPException(403, "Unknown project")


app = FastAPI(dependencies=[Depends(authorize)], docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
errors = (ConnectionErrorHTTP, OSError, RuntimeError, KeyError, ValueError)


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=3000, pattern=r"\S")


@app.get("/health")
def health():
    try:
        if any(item["name"] == MODEL for item in request("/api/tags")["models"]):
            return {"status": "ok", "model": MODEL}
    except errors:
        pass
    raise HTTPException(503, "Check Ollama and the installed model")


@app.post("/ask")
def answer(body: Question):
    try:
        return {"answer": ask(body.question)}
    except errors:
        raise HTTPException(503, "Ollama could not answer") from None


if __name__ == "__main__":
    if not KEY:
        raise SystemExit("Set PERSONAL_AI_KEY before starting the API.")
    uvicorn.run(app, host="127.0.0.1", port=8000, proxy_headers=False)
