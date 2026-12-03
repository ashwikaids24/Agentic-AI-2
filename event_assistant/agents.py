from datetime import date, datetime
import math


class EventPlanner:
    def __init__(self, venues, catalogue, knowledge_base):
        self.venues = venues
        self.catalogue = {item["id"]: item for item in catalogue["items"]}
        self.knowledge_base = knowledge_base

    def plan(self, request):
        eligible = [
            venue for venue in self.venues
            if venue["capacity"] >= request["attendees"]
            and request["event_type"] in venue["allowed_event_types"]
        ]
        if not eligible:
            raise ValueError(
                "No listed venue supports both the requested attendance and event type."
            )

        preferred = request.get("preferred_venue")
        preferred_venue = next(
            (venue for venue in self.venues if venue["name"] == preferred), None
        )
        preferred_is_eligible = preferred_venue in eligible
        preferred_is_suitable = (
            preferred_is_eligible
            and (
                "outdoor" not in preferred_venue["features"]
                or request.get("weather_contingency", False)
            )
        )
        context = self.knowledge_base.retrieve(
            "{} {} attendees {} venue capacity budget event".format(
                request["event_type"], request["attendees"], preferred or ""
            )
        )

        suitable = [
            venue for venue in eligible
            if "outdoor" not in venue["features"]
            or request.get("weather_contingency", False)
        ]
        ordered = sorted(suitable or eligible, key=lambda venue: (venue["fee"], venue["name"]))
        if preferred_is_suitable:
            ordered.remove(preferred_venue)
            ordered.insert(0, preferred_venue)

        requested_extras = [
            item_id for item_id, field in (
                ("catering", "include_catering"),
                ("av", "include_av"),
                ("decorations", "include_decorations"),
            ) if request.get(field, False)
        ]
        security_count = max(1, math.ceil(request["attendees"] / 100))
        budget = request["budget"]
        selected = None

        # Preserve the preferred venue and requested package when affordable;
        # otherwise try cheaper venues and remove optional extras in policy order.
        for venue in ordered:
            for number_to_remove in range(len(requested_extras) + 1):
                removed = set(requested_extras[-number_to_remove:]) if number_to_remove else set()
                included = [item for item in requested_extras if item not in removed]
                lines = [{"name": "Venue: " + venue["name"], "quantity": 1,
                          "unit": "event", "unit_cost": venue["fee"],
                          "total": venue["fee"], "required": True}]
                for item_id in included:
                    item = self.catalogue[item_id]
                    quantity = request["attendees"] if item["unit"] == "person" else 1
                    total = quantity * item["unit_cost"]
                    lines.append({
                        "name": item["name"], "quantity": quantity, "unit": item["unit"],
                        "unit_cost": item["unit_cost"], "total": total, "required": False,
                    })
                security = self.catalogue["security"]
                security_total = security_count * security["unit_cost"]
                lines.append({
                    "name": security["name"], "quantity": security_count,
                    "unit": security["unit"], "unit_cost": security["unit_cost"],
                    "total": security_total, "required": True,
                })
                total = sum(line["total"] for line in lines)
                if total <= budget:
                    selected = (venue, lines, total, included, removed)
                    break
            if selected:
                break

        if selected:
            venue, lines, total, included, removed = selected
        else:
            venue = min(eligible, key=lambda item: (item["fee"], item["name"]))
            lines = [{"name": "Venue: " + venue["name"], "quantity": 1,
                      "unit": "event", "unit_cost": venue["fee"],
                      "total": venue["fee"], "required": True}]
            security = self.catalogue["security"]
            lines.append({
                "name": security["name"], "quantity": security_count,
                "unit": security["unit"], "unit_cost": security["unit_cost"],
                "total": security_count * security["unit_cost"], "required": True,
            })
            total = sum(line["total"] for line in lines)
            included, removed = [], set(requested_extras)

        changes = []
        if preferred and not preferred_is_eligible:
            changes.append(
                "The preferred venue was not eligible for this attendance or event type; "
                "an eligible venue was selected."
            )
        elif preferred and not preferred_is_suitable:
            changes.append(
                "The preferred outdoor venue requires a weather contingency; an indoor "
                "eligible venue was selected instead."
            )
        elif preferred and venue["name"] != preferred:
            changes.append(
                "The preferred venue exceeded the budget; a lower-cost eligible venue "
                "was selected."
            )
        if removed:
            changes.append(
                "Optional items were removed to meet the budget, following the guideline "
                "priority order (decorations, AV, then catering): {}.".format(
                    ", ".join(self.catalogue[item]["name"] for item in requested_extras
                              if item in removed)
                )
            )
        if total > budget:
            changes.append(
                "The required venue and security costs alone exceed the stated budget; "
                "the proposal is not budget-compliant."
            )

        citations = [
            {"id": document["id"], "title": document["title"],
             "source": document["source"], "excerpt": document["text"]}
            for document in context
        ]
        return {
            "venue": venue,
            "budget": budget,
            "budget_lines": lines,
            "estimated_total": total,
            "budget_remaining": budget - total,
            "budget_compliant": total <= budget,
            "included_optional_items": included,
            "omitted_optional_items": [
                self.catalogue[item]["name"] for item in requested_extras
                if item in removed
            ],
            "resolution_notes": changes,
            "rag_citations": citations,
        }


class BudgetReviewer:
    def review(self, request, plan):
        total = sum(line["total"] for line in plan["budget_lines"])
        required_cost = sum(
            line["total"] for line in plan["budget_lines"] if line["required"]
        )
        return {
            "agent": "Budget Reviewer",
            "budget": request["budget"],
            "estimated_total": total,
            "remaining": request["budget"] - total,
            "required_cost": required_cost,
            "within_budget": total <= request["budget"],
            "findings": (
                ["Estimated costs exceed the organizer's budget."]
                if total > request["budget"] else
                ["The estimate is within budget; required safety costs are preserved."]
            ),
        }


class PolicyReviewer:
    """Policy checks run by the separate A2A service."""

    def __init__(self, venues, knowledge_base):
        self.venues = venues
        self.knowledge_base = knowledge_base

    def review(self, request, proposal):
        venue = proposal["venue"]
        findings = []
        if request["attendees"] > venue["capacity"]:
            findings.append({
                "severity": "blocking", "code": "capacity",
                "message": "Attendance exceeds the selected venue's capacity.",
            })
        if request["event_type"] not in venue["allowed_event_types"]:
            findings.append({
                "severity": "blocking", "code": "event_type",
                "message": "The selected venue does not permit this event type.",
            })
        try:
            event_date = date.fromisoformat(request["event_date"])
            days_notice = (event_date - date.today()).days
            if days_notice < 14:
                findings.append({
                    "severity": "blocking", "code": "lead_time",
                    "message": "Less than 14 calendar days' notice; an explicit exception is required.",
                })
        except ValueError:
            findings.append({
                "severity": "blocking", "code": "event_date",
                "message": "The event date is invalid.",
            })

        try:
            end_time = datetime.strptime(request["end_time"], "%H:%M").time()
            if end_time.hour > 21 or (end_time.hour == 21 and end_time.minute > 0):
                findings.append({
                    "severity": "blocking", "code": "sound_hours",
                    "message": "The event ends after the 9:00 PM amplified-sound cutoff.",
                })
        except ValueError:
            findings.append({
                "severity": "blocking", "code": "end_time",
                "message": "The event end time is invalid.",
            })

        if venue.get("id") == "venue-outdoor-quad" and not request.get("weather_contingency"):
            findings.append({
                "severity": "blocking", "code": "weather_contingency",
                "message": "An outdoor event requires a weather contingency.",
            })
        citations = self.knowledge_base.retrieve(
            "{} {} {} venue safety lead time sound weather".format(
                venue["name"], request["event_type"], request["end_time"]
            )
        )
        return {
            "agent": "Policy Reviewer (A2A)",
            "passed": not findings,
            "findings": findings,
            "citations": [
                {"id": document["id"], "title": document["title"],
                 "source": document["source"], "excerpt": document["text"]}
                for document in citations
            ],
        }
