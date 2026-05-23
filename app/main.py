import hmac
import hashlib
import json
import os

from fastapi import FastAPI, Request, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse

from app.reviewer import process_pull_request

app = FastAPI(title="AI Code Review Bot", version="1.0.0")


def verify_github_signature(payload: bytes, signature: str) -> bool:
    secret = os.environ.get("GITHUB_WEBHOOK_SECRET", "")
    if not secret:
        return True  # Skip verification in dev mode
    expected = "sha256=" + hmac.new(
        secret.encode(), payload, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


@app.get("/")
async def health():
    return {"status": "ok", "bot": "AI Code Review Bot v1.0"}


@app.post("/webhook")
async def github_webhook(request: Request, background_tasks: BackgroundTasks):
    payload_bytes = await request.body()
    signature = request.headers.get("X-Hub-Signature-256", "")

    if not verify_github_signature(payload_bytes, signature):
        raise HTTPException(status_code=401, detail="Invalid signature")

    event = request.headers.get("X-GitHub-Event", "")
    if event != "pull_request":
        return JSONResponse({"status": "ignored", "event": event})

    payload = json.loads(payload_bytes)
    action = payload.get("action", "")

    if action not in ("opened", "synchronize", "reopened"):
        return JSONResponse({"status": "ignored", "action": action})

    pr_data = {
        "repo": payload["repository"]["full_name"],
        "pr_number": payload["pull_request"]["number"],
        "base_sha": payload["pull_request"]["base"]["sha"],
        "head_sha": payload["pull_request"]["head"]["sha"],
        "title": payload["pull_request"]["title"],
        "author": payload["pull_request"]["user"]["login"],
    }

    background_tasks.add_task(process_pull_request, pr_data)
    return JSONResponse({"status": "processing", "pr": pr_data["pr_number"]})
