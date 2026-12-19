import json
from types import SimpleNamespace

from src.processors.ai_header_mapper import suggest_header_mapping


class FakeClient:
    def __init__(self, response):
        self.response = response

    def chat(self, **kwargs):
        return SimpleNamespace(
            message=SimpleNamespace(content=json.dumps(self.response))
        )


def test_valid_header_suggestion(monkeypatch):
    monkeypatch.setattr(
        "src.processors.ai_header_mapper.load_ai_settings",
        lambda: {"enabled": True, "model": "test-model"}
    )

    client = FakeClient({
        "suggestions": [{
            "original_header": "Call Location",
            "canonical_field": "Incident Location",
            "reason": "Both describe the call address."
        }]
    })

    result = suggest_header_mapping(
        ["Call Location"],
        ["Incident Location", "Dispatch Date"],
        "call_log",
        client
    )

    assert result["suggestions"][0]["canonical_field"] == "Incident Location"
    assert result["suggestions"][0]["status"] == "AI SUGGESTION - MANUAL REVIEW"


def test_unknown_header_is_rejected(monkeypatch):
    monkeypatch.setattr(
        "src.processors.ai_header_mapper.load_ai_settings",
        lambda: {"enabled": True, "model": "test-model"}
    )

    client = FakeClient({
        "suggestions": [{
            "original_header": "Mystery Column",
            "canonical_field": "Incident Location",
            "reason": "Guess"
        }]
    })

    result = suggest_header_mapping(
        ["Call Location"],
        ["Incident Location"],
        "call_log",
        client
    )

    assert result["suggestions"] == []


def test_unknown_canonical_field_is_rejected(monkeypatch):
    monkeypatch.setattr(
        "src.processors.ai_header_mapper.load_ai_settings",
        lambda: {"enabled": True, "model": "test-model"}
    )

    client = FakeClient({
        "suggestions": [{
            "original_header": "Call Location",
            "canonical_field": "Invented Field",
            "reason": "Guess"
        }]
    })

    result = suggest_header_mapping(
        ["Call Location"],
        ["Incident Location"],
        "call_log",
        client
    )

    assert result["suggestions"] == []


def test_ops_fnumber_cannot_be_ai_mapped(monkeypatch):
    monkeypatch.setattr(
        "src.processors.ai_header_mapper.load_ai_settings",
        lambda: {"enabled": True, "model": "test-model"}
    )

    client = FakeClient({
        "suggestions": [{
            "original_header": "Response ID",
            "canonical_field": "EMS Response Number - eResponse.04",
            "reason": "Looks similar."
        }]
    })

    result = suggest_header_mapping(
        ["Response ID"],
        [
            "EMS Response Number - eResponse.04",
            "Covering Other EMS Agency"
        ],
        "ops_report",
        client
    )

    assert result["suggestions"] == []


def test_duplicate_suggestions_are_rejected(monkeypatch):
    monkeypatch.setattr(
        "src.processors.ai_header_mapper.load_ai_settings",
        lambda: {"enabled": True, "model": "test-model"}
    )

    client = FakeClient({
        "suggestions": [
            {
                "original_header": "Call Location",
                "canonical_field": "Incident Location",
                "reason": "First suggestion."
            },
            {
                "original_header": "Where",
                "canonical_field": "Incident Location",
                "reason": "Duplicate field."
            }
        ]
    })

    result = suggest_header_mapping(
        ["Call Location", "Where"],
        ["Incident Location"],
        "call_log",
        client
    )

    assert len(result["suggestions"]) == 1


def test_ai_disabled(monkeypatch):
    monkeypatch.setattr(
        "src.processors.ai_header_mapper.load_ai_settings",
        lambda: {"enabled": False}
    )

    result = suggest_header_mapping(
        ["Call Location"],
        ["Incident Location"],
        "call_log"
    )

    assert result["status"] == "AI DISABLED"
    assert result["suggestions"] == []


def test_invalid_source_rejected():
    try:
        suggest_header_mapping(
            ["Header"],
            ["Field"],
            "unknown"
        )
        assert False, "Expected ValueError"
    except ValueError:
        pass


def test_ai_failure_requires_manual_review(monkeypatch):
    monkeypatch.setattr(
        "src.processors.ai_header_mapper.load_ai_settings",
        lambda: {"enabled": True, "model": "test-model"}
    )

    class BrokenClient:
        def chat(self, **kwargs):
            raise RuntimeError("Ollama unavailable")

    result = suggest_header_mapping(
        ["Call Location"],
        ["Incident Location"],
        "call_log",
        BrokenClient()
    )

    assert result["suggestions"] == []
    assert result["status"] == "AI UNAVAILABLE - MANUAL REVIEW"
