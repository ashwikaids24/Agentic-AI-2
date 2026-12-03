import os

import requests
from dotenv import load_dotenv

load_dotenv()


def send_to_n8n(event_type, payload):
    setting = (
        "N8N_REQUEST_WEBHOOK_URL" if event_type == "request"
        else "N8N_DECISION_WEBHOOK_URL"
    )
    url = os.getenv(setting, "").strip()
    if not url:
        return {"configured": False, "ok": False, "message": "n8n webhook is not configured."}
    try:
        response = requests.post(
            url,
            json={"event_type": event_type, **payload},
            timeout=8,
        )
        response.raise_for_status()
        return {"configured": True, "ok": True, "message": "n8n accepted the event."}
    except requests.RequestException as error:
        return {"configured": True, "ok": False, "message": "n8n webhook failed: " + str(error)}
