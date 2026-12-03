import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from event_assistant.agents import PolicyReviewer
from event_assistant.orchestrator import EventOrchestrator
from event_assistant.rag import KnowledgeBase
from event_assistant.storage import EventStore


class FakePolicyClient:
    def __init__(self):
        data_dir = Path(__file__).resolve().parents[1] / "data"
        with (data_dir / "venue_rules.json").open(encoding="utf-8") as source:
            venues = json.load(source)
        self.reviewer = PolicyReviewer(venues, KnowledgeBase(data_dir))

    def review(self, request, proposal):
        return self.reviewer.review(request, proposal)


def sample_request(**overrides):
    request = {
        "title": "Research Open Day",
        "event_type": "academic",
        "attendees": 60,
        "event_date": (date.today() + timedelta(days=30)).isoformat(),
        "start_time": "17:00",
        "end_time": "20:00",
        "preferred_venue": None,
        "budget": 30000,
        "include_catering": True,
        "include_av": False,
        "include_decorations": False,
        "weather_contingency": False,
    }
    request.update(overrides)
    return request


class EventAssistantTests(unittest.TestCase):
    def setUp(self):
        self.orchestrator = EventOrchestrator(policy_client=FakePolicyClient())

    def test_selects_capacity_eligible_venue_and_returns_rag_citations(self):
        proposal = self.orchestrator.prepare(sample_request(attendees=100))
        self.assertEqual(proposal["venue"]["name"], "Campus Hall")
        self.assertTrue(proposal["rag_citations"])
        self.assertTrue(proposal["approval_eligible"])

    def test_budget_conflict_drops_optional_items_before_required_security(self):
        proposal = self.orchestrator.prepare(sample_request(
            attendees=60, budget=18000, include_catering=True,
            include_av=True, include_decorations=True,
        ))
        self.assertTrue(proposal["budget_review"]["within_budget"])
        required_lines = [line for line in proposal["budget_lines"] if line["required"]]
        self.assertEqual([line["name"] for line in required_lines[-1:]], ["Security staff"])
        self.assertEqual(required_lines[-1]["quantity"], 1)
        self.assertTrue(proposal["omitted_optional_items"])

    def test_outdoor_venue_requires_weather_contingency_and_blocks_approval(self):
        proposal = self.orchestrator.prepare(sample_request(
            attendees=250, preferred_venue="Outdoor Quad"
        ))
        self.assertFalse(proposal["approval_eligible"])
        self.assertIn(
            "weather_contingency",
            [finding["code"] for finding in proposal["policy_review"]["findings"]],
        )

    def test_faculty_decision_requires_eligible_proposal_and_persists(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = EventStore(str(Path(temp_dir) / "events.sqlite3"))
            proposal = self.orchestrator.prepare(sample_request())
            event_id = store.register(sample_request(), proposal)
            saved = store.decide(event_id, "Dr. Faculty", "approved", "Looks good")
            self.assertEqual(saved["decision"], "approved")
            self.assertEqual(store.get(event_id)["status"], "approved")

    def test_faculty_cannot_approve_policy_blocker(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = EventStore(str(Path(temp_dir) / "events.sqlite3"))
            proposal = self.orchestrator.prepare(sample_request(
                attendees=250, preferred_venue="Outdoor Quad"
            ))
            event_id = store.register(sample_request(
                attendees=250, preferred_venue="Outdoor Quad"
            ), proposal)
            with self.assertRaisesRegex(ValueError, "Approval is blocked"):
                store.decide(event_id, "Dr. Faculty", "approved")


if __name__ == "__main__":
    unittest.main()
