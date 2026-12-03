import json
from pathlib import Path

from event_assistant.agents import BudgetReviewer, EventPlanner
from event_assistant.a2a import A2AReviewerClient
from event_assistant.rag import KnowledgeBase


class EventOrchestrator:
    def __init__(self, data_dir=None, policy_client=None):
        self.data_dir = Path(data_dir or Path(__file__).resolve().parents[1] / "data")
        with (self.data_dir / "venue_rules.json").open(encoding="utf-8") as source:
            self.venues = json.load(source)
        with (self.data_dir / "cost_catalogue.json").open(encoding="utf-8") as source:
            self.catalogue = json.load(source)
        self.knowledge_base = KnowledgeBase(self.data_dir)
        self.planner = EventPlanner(self.venues, self.catalogue, self.knowledge_base)
        self.budget_reviewer = BudgetReviewer()
        self.policy_client = policy_client or A2AReviewerClient()

    def prepare(self, request):
        plan = self.planner.plan(request)
        budget_review = self.budget_reviewer.review(request, plan)
        proposal = {
            "event": {
                "title": request["title"],
                "event_type": request["event_type"],
                "event_date": request["event_date"],
                "start_time": request["start_time"],
                "end_time": request["end_time"],
                "attendees": request["attendees"],
            },
            **plan,
            "budget_review": budget_review,
        }
        policy_review = self.policy_client.review(request, proposal)
        proposal["policy_review"] = policy_review
        proposal["approval_eligible"] = (
            budget_review["within_budget"] and policy_review["passed"]
        )
        proposal["status"] = "awaiting_faculty_approval"
        return proposal
