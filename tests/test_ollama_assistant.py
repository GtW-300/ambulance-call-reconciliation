import json
from types import SimpleNamespace

from src.core.ollama_assistant import suggest_address_matches


class FakeOllama:
    def __init__(self, response):
        self.response = response

    def chat(self, **kwargs):
        return SimpleNamespace(
            message=SimpleNamespace(content=json.dumps(self.response))
        )


def test_ai_answers_outside_the_list_are_rejected():
    for answer in ("999 FAKE ROAD", "NONE"):
        result = suggest_address_matches(
            "123 Main Street",
            ["123 MAIN ST"],
            client=FakeOllama({"best_match": answer, "reason": ""}),
        )
        assert result["suggestions"] == []


def test_ai_only_returns_supplied_candidates():
    fake = FakeOllama({
        "best_match": "123 MAIN ST",
        "reason": "Possible formatting difference."
    })

    result = suggest_address_matches(
        "123 Main Street",
        ["123 MAIN ST", "456 OAK RD"],
        client=fake
    )

    assert result["suggestions"] == ["123 MAIN ST"]
    assert result["status"] == "AI SUGGESTION - MANUAL REVIEW"


def test_empty_address_returns_without_calling_ai():
    result = suggest_address_matches(
        "",
        ["123 MAIN ST"]
    )

    assert result["suggestions"] == []
    assert result["status"] == "INVALID ADDRESS"


def test_empty_candidate_list_returns_without_calling_ai():
    result = suggest_address_matches(
        "123 Main Street",
        []
    )

    assert result["suggestions"] == []
    assert result["status"] == "NO CANDIDATES"

def test_different_street_number_is_rejected_before_ai():
    class ShouldNotBeCalled:
        def chat(self, **kwargs):
            raise AssertionError("Ollama should not be called.")

    result = suggest_address_matches(
        "900 Pine Road",
        ["123 MAIN ST", "456 OAK RD"],
        client=ShouldNotBeCalled()
    )

    assert result["suggestions"] == []
    assert result["status"] == (
        "NO SAFE CANDIDATES - STREET NUMBER MISMATCH"
    )
