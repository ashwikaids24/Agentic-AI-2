import json
import os
import uuid

import requests


class A2AReviewerClient:
    """Discovers and invokes the remote policy agent using A2A JSON-RPC."""

    def __init__(self, base_url=None, timeout=8):
        self.base_url = (base_url or os.getenv(
            "A2A_POLICY_REVIEWER_URL", "http://127.0.0.1:8100"
        )).rstrip("/")
        self.timeout = timeout

    def review(self, request_data, proposal):
        try:
            card_response = requests.get(
                self.base_url + "/.well-known/agent-card.json",
                timeout=self.timeout,
            )
            card_response.raise_for_status()
            card = card_response.json()
            payload = json.dumps({"request": request_data, "proposal": proposal})
            response = requests.post(
                card["url"],
                json={
                    "jsonrpc": "2.0",
                    "id": str(uuid.uuid4()),
                    "method": "message/send",
                    "params": {
                        "message": {
                            "messageId": str(uuid.uuid4()),
                            "role": "user",
                            "parts": [{"kind": "text", "text": payload}],
                        }
                    },
                },
                timeout=self.timeout,
            )
            response.raise_for_status()
            result = response.json()
            if result.get("error"):
                raise RuntimeError(result["error"].get("message", "A2A request failed"))
            parts = result["result"]["artifacts"][0]["parts"]
            return json.loads(next(part["text"] for part in parts if "text" in part))
        except (requests.RequestException, KeyError, ValueError, StopIteration) as error:
            raise RuntimeError(
                "A2A policy reviewer is unavailable or returned an invalid response: "
                + str(error)
            ) from error
