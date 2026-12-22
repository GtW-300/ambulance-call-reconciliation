import json
from types import SimpleNamespace

import pandas as pd
import pytest

from src.core.location_review import (
    apply_location_review,
    build_location_review,
    find_candidates,
)

REFERENCE = pd.DataFrame({
    "NORMALIZED_ADDRESS": [
        "12 MAPLE AVE", "12 MAPLE AVE", "12 MARBLE AVE", "120 MAPLE AVE",
        "12 ZEBRA CT",
    ],
    "REPORTING_MUNICIPALITY": [
        "West Goshen", "Caln", "Westtown", "West Goshen", "Westtown",
    ],
})


class FakeOllama:
    def __init__(self, answer):
        self.answer = answer
        self.requests = []

    def chat(self, **kwargs):
        self.requests.append(kwargs)
        content = json.dumps({"best_match": self.answer, "reason": "Typo"})
        return SimpleNamespace(message=SimpleNamespace(content=content))


def make_calls():
    unknown = "MANUAL REVIEW - LOCATION UNKNOWN"
    rows = [
        (2, "F1", "12 Mapel Avenue", unknown, None),
        (3, "", "", unknown, None),
        (4, "F1", "1 Ford Rd", "MANUAL MUNICIPALITY REVIEW", "Chadds Ford"),
        (5, "F2", "12 Maple Ave", "VERIFIED", "Caln"),
    ]
    calls = pd.DataFrame(rows, columns=[
        "Source Row", "Fnumber", "Active Alert Address",
        "Geographic Verification", "Verified Municipality",
    ])
    return calls.assign(**{
        "Active Alert City": "", "Coordinate Verification": "",
        "Address Verification": "", "Municipality Source": "",
        "Location Review Note": "", "AI Suggested Address": "",
    })


@pytest.fixture(autouse=True)
def ai_enabled(monkeypatch):
    monkeypatch.setattr(
        "src.core.ollama_assistant.load_ai_settings",
        lambda: {"enabled": True, "model": "test-model"},
    )


def test_candidates_share_the_house_number_and_a_similar_street():
    candidates = find_candidates("12 Mapel Avenue", REFERENCE)

    assert candidates["12 MAPLE AVE, West Goshen"] == "West Goshen"
    assert candidates["12 MAPLE AVE, Caln"] == "Caln"
    assert not any(label.startswith("120") for label in candidates)
    assert "12 ZEBRA CT, Westtown" not in candidates
    assert find_candidates("12 QQXZV AVE", REFERENCE) == {}
    assert find_candidates("Main St & Oak Rd", REFERENCE) == {}


def test_only_unplaced_calls_are_reviewed_and_ai_sees_only_address_typos():
    client = FakeOllama("12 MAPLE AVE, Caln")
    review = build_location_review(make_calls(), REFERENCE, client)

    assert review["Source Row"].tolist() == [2, 3, 4]
    assert review["AI Suggested Municipality"].tolist() == ["Caln", "", ""]
    assert len(client.requests) == 1


def test_only_the_reviewers_choices_are_applied():
    calls = make_calls()
    review = build_location_review(
        calls, REFERENCE, FakeOllama("12 MAPLE AVE, Caln")
    )

    apply_location_review(calls, review, {4: "Chadds Ford"})

    # The AI suggestion on row 2 was not accepted, so nothing changes there.
    assert calls["Geographic Verification"].tolist() == [
        "MANUAL REVIEW - LOCATION UNKNOWN",
        "MANUAL REVIEW - LOCATION UNKNOWN", "VERIFIED", "VERIFIED",
    ]
    assert calls.loc[0, "AI Suggested Address"] == "12 MAPLE AVE, Caln"
    assert calls.loc[2, "Municipality Source"] == "Manual review"
    assert calls.loc[3, "Municipality Source"] == ""

    with pytest.raises(ValueError, match="row 2"):
        apply_location_review(calls, review, {2: "Somewhere Else"})
