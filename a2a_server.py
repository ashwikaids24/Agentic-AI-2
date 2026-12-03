import json
import os
import uuid
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from event_assistant.agents import PolicyReviewer
from event_assistant.rag import KnowledgeBase


DATA_DIR = Path(__file__).resolve().parent / "data"
with (DATA_DIR / "venue_rules.json").open(encoding="utf-8") as source:
    VENUES = json.load(source)

app = FastAPI(title="College Event Policy Reviewer (A2A)")
reviewer = PolicyReviewer(VENUES, KnowledgeBase(DATA_DIR))


@app.get("/.well-known/agent-card.json")
async def agent_card(request: Request):
    public_url = (
        os.getenv("A2A_PUBLIC_URL") or str(request.base_url)
    ).rstrip("/")
    return {
        "name": "College Event Policy Reviewer",
        "description": "Checks college event proposals against venue rules and event guidelines.",
        "url": public_url + "/",
        "version": "1.0.0",
        "protocolVersion": "0.3.0",
        "capabilities": {"streaming": False},
        "defaultInputModes": ["text/plain"],
        "defaultOutputModes": ["text/plain"],
        "skills": [{
            "id": "review-event-policy",
            "name": "Review event policy",
            "description": "Check event dates, venue capacity, event type, and operating rules.",
            "tags": ["college-events", "policy", "venue"],
        }],
    }


@app.post("/")
async def message_send(request: Request):
    body = await request.json()
    if body.get("jsonrpc") != "2.0" or body.get("method") != "message/send":
        return JSONResponse({
            "jsonrpc": "2.0", "id": body.get("id"),
            "error": {"code": -32601, "message": "Expected JSON-RPC method message/send"},
        }, status_code=400)
    try:
        message = body["params"]["message"]
        text = next(part["text"] for part in message["parts"] if part.get("kind") == "text")
        payload = json.loads(text)
        result = reviewer.review(payload["request"], payload["proposal"])
        output = json.dumps(result)
    except (KeyError, ValueError, StopIteration, TypeError) as error:
        return JSONResponse({
            "jsonrpc": "2.0", "id": body.get("id"),
            "error": {"code": -32602, "message": "Invalid policy review request: " + str(error)},
        }, status_code=400)
    return {
        "jsonrpc": "2.0",
        "id": body.get("id"),
        "result": {
            "id": str(uuid.uuid4()),
            "contextId": str(uuid.uuid4()),
            "status": {"state": "completed"},
            "artifacts": [{
                "artifactId": str(uuid.uuid4()),
                "name": "Policy review",
                "parts": [{"kind": "text", "text": output}],
            }],
        },
    }
