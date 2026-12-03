import json
import re
from pathlib import Path


class KnowledgeBase:
    """Small, dependency-light retrieval layer over the supplied event documents."""

    def __init__(self, data_dir=None):
        self.data_dir = Path(data_dir or Path(__file__).resolve().parents[1] / "data")
        self.documents = []
        for filename in ("event_guidelines.json", "venue_rules.json"):
            with (self.data_dir / filename).open(encoding="utf-8") as source:
                records = json.load(source)
            for record in records:
                self.documents.append({
                    "id": record["id"],
                    "title": record.get("title", record.get("name", record["id"])),
                    "source": record.get("source", "Venue rules catalogue"),
                    "text": record.get("text", " ".join(record.get("rules", []))),
                    "tags": record.get("tags", []) + record.get("allowed_event_types", []),
                })

    @staticmethod
    def _terms(value):
        return set(re.findall(r"[a-z0-9]+", value.lower()))

    def retrieve(self, query, limit=4):
        query_terms = self._terms(query)
        if not query_terms:
            return []
        scored = []
        for document in self.documents:
            searchable = " ".join(
                [document["title"], document["text"], " ".join(document["tags"])]
            )
            terms = self._terms(searchable)
            score = len(query_terms & terms)
            if score:
                scored.append((score, document))
        scored.sort(key=lambda result: (-result[0], result[1]["id"]))
        return [document for _, document in scored[:limit]]

    @staticmethod
    def format_context(documents):
        return "\n\n".join(
            "[{id}] {title} ({source}): {text}".format(**document)
            for document in documents
        )
