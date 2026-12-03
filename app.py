import json
from datetime import date, time, timedelta
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from event_assistant.integrations import send_to_n8n
from event_assistant.orchestrator import EventOrchestrator
from event_assistant.storage import EventStore

load_dotenv()
ROOT = Path(__file__).resolve().parent
with (ROOT / "data" / "venue_rules.json").open(encoding="utf-8") as source:
    VENUES = json.load(source)

st.set_page_config(page_title="College Event Planning Assistant", page_icon="🎓", layout="wide")
st.title("🎓 College Event Planning Assistant")
st.caption("Create a policy-aware event proposal. Every proposal requires a faculty decision.")

store = EventStore()
if "active_event_id" not in st.session_state:
    st.session_state.active_event_id = None

with st.sidebar:
    st.header("Request an event proposal")
    title = st.text_input("Event name", placeholder="e.g. Annual Research Showcase")
    event_type = st.selectbox("Event type", ["academic", "social", "cultural", "fundraising"])
    attendees = st.number_input("Expected attendees", min_value=1, max_value=1000, value=60, step=1)
    event_date = st.date_input("Event date", value=date.today() + timedelta(days=30),
                               min_value=date.today())
    start_time = st.time_input("Start time", value=time(17, 0), step=900)
    end_time = st.time_input("End time", value=time(20, 0), step=900)
    preferred_venue = st.selectbox("Preferred venue (optional)",
                                   ["No preference"] + [venue["name"] for venue in VENUES])
    budget = st.number_input("Maximum budget (INR)", min_value=0, value=30000, step=1000)
    include_catering = st.checkbox("Include catering", value=True)
    include_av = st.checkbox("Include AV equipment", value=False)
    include_decorations = st.checkbox("Include decorations", value=False)
    weather_contingency = st.checkbox("Weather contingency (required outdoors)", value=False)

    if st.button("Prepare proposal", type="primary", use_container_width=True):
        if not title.strip():
            st.error("Enter an event name before preparing a proposal.")
        elif end_time <= start_time:
            st.error("The end time must be later than the start time.")
        else:
            request_data = {
                "title": title.strip(),
                "event_type": event_type,
                "attendees": int(attendees),
                "event_date": event_date.isoformat(),
                "start_time": start_time.strftime("%H:%M"),
                "end_time": end_time.strftime("%H:%M"),
                "preferred_venue": None if preferred_venue == "No preference" else preferred_venue,
                "budget": int(budget),
                "include_catering": include_catering,
                "include_av": include_av,
                "include_decorations": include_decorations,
                "weather_contingency": weather_contingency,
            }
            try:
                with st.spinner("Planner, budget reviewer, and A2A policy reviewer are working..."):
                    proposal = EventOrchestrator().prepare(request_data)
                event_id = store.register(request_data, proposal)
                st.session_state.active_event_id = event_id
                n8n_result = send_to_n8n("request", {
                    "event_id": event_id,
                    "request": request_data,
                    "proposal": proposal,
                })
                st.session_state.last_n8n_result = n8n_result
                st.rerun()
            except (ValueError, RuntimeError) as error:
                st.error(str(error))

active = store.get(st.session_state.active_event_id) if st.session_state.active_event_id else None
if active:
    proposal = active["proposal"]
    st.subheader(proposal["event"]["title"])
    st.caption("Request ID: `{}` · Status: **{}**".format(active["event_id"], active["status"].replace("_", " ").title()))
    if active["status"] in ("approved", "rejected"):
        st.success("Faculty decision recorded: **{}**".format(active["status"].title())) if active["status"] == "approved" else st.error("Faculty decision recorded: **Rejected**")

    first, second, third = st.columns(3)
    first.metric("Venue", proposal["venue"]["name"])
    second.metric("Estimated total", "₹{:,.0f}".format(proposal["estimated_total"]))
    third.metric("Budget remaining", "₹{:,.0f}".format(proposal["budget_remaining"]))

    st.markdown("### Proposed budget")
    st.dataframe([{
        "Item": line["name"], "Quantity": line["quantity"],
        "Unit cost": "₹{:,.0f}".format(line["unit_cost"]),
        "Total": "₹{:,.0f}".format(line["total"]),
        "Required": "Yes" if line["required"] else "No",
    } for line in proposal["budget_lines"]], use_container_width=True, hide_index=True)

    st.markdown("### Agent reviews")
    budget_review = proposal["budget_review"]
    st.write("**Budget Reviewer:** " + ("Within budget." if budget_review["within_budget"] else "Over budget."))
    for finding in budget_review["findings"]:
        st.write("- " + finding)
    policy_review = proposal["policy_review"]
    st.write("**Policy Reviewer (A2A):** " + ("Passed." if policy_review["passed"] else "Changes required."))
    for finding in policy_review["findings"]:
        st.warning("{}: {}".format(finding["code"], finding["message"]))
    for note in proposal["resolution_notes"]:
        st.info(note)
    if proposal["omitted_optional_items"]:
        st.write("**Omitted optional items:** " + ", ".join(proposal["omitted_optional_items"]))

    with st.expander("RAG evidence and source citations", expanded=True):
        for citation in proposal["rag_citations"]:
            st.markdown("**{}** — `{}` · {}".format(
                citation["title"], citation["id"], citation["source"]
            ))
            st.caption(citation["excerpt"])
        for citation in policy_review["citations"]:
            st.markdown("**{}** — `{}` · {}".format(
                citation["title"], citation["id"], citation["source"]
            ))
            st.caption(citation["excerpt"])

    if active["status"] == "awaiting_faculty_approval":
        st.markdown("### Faculty approval")
        if not proposal["approval_eligible"]:
            st.warning("Approval is disabled until all budget and policy blockers are resolved. Rejecting remains available.")
        with st.form("faculty_decision"):
            faculty_name = st.text_input("Faculty approver name")
            comment = st.text_area("Decision comment (optional)")
            approve_col, reject_col = st.columns(2)
            with approve_col:
                approve = st.form_submit_button("Approve proposal", type="primary",
                                               disabled=not proposal["approval_eligible"])
            with reject_col:
                reject = st.form_submit_button("Reject proposal")
        if approve or reject:
            if not faculty_name.strip():
                st.error("Enter the faculty approver's name.")
            else:
                decision = "approved" if approve else "rejected"
                try:
                    saved_decision = store.decide(
                        active["event_id"], faculty_name, decision, comment
                    )
                    integration = send_to_n8n("decision", saved_decision)
                    st.session_state.last_n8n_result = integration
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))

if "last_n8n_result" in st.session_state:
    result = st.session_state.last_n8n_result
    if result["ok"]:
        st.toast("n8n webhook accepted the latest event.")
    elif result["configured"]:
        st.warning(result["message"])
    else:
        st.info("Set N8N_REQUEST_WEBHOOK_URL and N8N_DECISION_WEBHOOK_URL to send requests and faculty decisions to n8n.")

with st.expander("Recent requests"):
    requests = store.list_requests()
    if not requests:
        st.caption("No event requests yet.")
    else:
        for row in requests[:10]:
            label = "{} · {} · {}".format(
                row["request"]["title"], row["request"]["event_date"],
                row["status"].replace("_", " ").title()
            )
            if st.button(label, key="request-" + row["event_id"]):
                st.session_state.active_event_id = row["event_id"]
                st.rerun()
