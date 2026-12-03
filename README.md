# College Event Planning Assistant

A Streamlit application that drafts event proposals from the supplied event guidelines, venue rules, and cost catalogue. The Event Planner and Budget Reviewer run in the app; the Policy Reviewer is a separate A2A service. Retrieval evidence is shown with source IDs. Proposals are saved locally and cannot be approved until budget and policy blockers are clear. A named faculty member must approve or reject each proposal.

> The included rules, venues, prices, and guidelines are illustrative sample data. Replace them with institution-approved documents before operational use.

## Run locally (Windows)

```powershell
cd "D:\My Project\agentic ai 1\college_event_assistant"
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
py run.py
```

`run.py` starts the A2A policy-reviewer service and then Streamlit. To run each service separately:

```powershell
uvicorn a2a_server:app --host 127.0.0.1 --port 8100
streamlit run app.py
```

The A2A agent card is served at `http://127.0.0.1:8100/.well-known/agent-card.json`. Set `A2A_POLICY_REVIEWER_URL` when using a separately hosted reviewer. The reviewer accepts JSON-RPC `message/send` requests and returns its review as an A2A text artifact.

## n8n request and approval logging

1. Import `n8n_event_workflow.json` into n8n and activate it.
2. Set `N8N_REQUEST_WEBHOOK_URL` to the production URL for `/webhook/college-event-request`.
3. Set `N8N_DECISION_WEBHOOK_URL` to the production URL for `/webhook/college-event-decision`.
4. The workflow retains successful execution data. Keep successful execution data enabled in n8n settings to retain request payloads and faculty decisions.

The app posts the full registered request and proposal to the request webhook, then posts each named faculty decision to the decision webhook. Local request and approval audit records are also stored in SQLite (`EVENT_DB_PATH`, default `event_assistant.sqlite3`). The UI explicitly reports unconfigured or failed n8n webhooks; local audit persistence is independent.

## Project structure

- `app.py` — request form, reviews, RAG citations, and faculty decision UI
- `event_assistant/agents.py` — Event Planner, Budget Reviewer, and Policy Reviewer logic
- `event_assistant/a2a.py`, `a2a_server.py` — A2A discovery and remote policy review
- `event_assistant/rag.py` — lightweight retrieval from the bundled guideline and venue documents
- `event_assistant/orchestrator.py` — multi-agent proposal flow
- `event_assistant/storage.py` — durable request and faculty decision history
- `event_assistant/integrations.py` — n8n webhook integration
- `data/` — sample event guidelines, venue rules, and cost catalogue

## Tests

```powershell
python -m unittest discover -s tests -v
```
