import json

import pandas as pd
import pytest

from src.core.date_recovery import analyze_dispatch_dates


class FakeResponse:
    def __init__(self, content):
        self.message = type("Message", (), {"content": content})()


class FakeOllama:
    def __init__(self, results):
        self.results = results
        self.prompts = []

    def _reply(self):
        year, month, day = self.results[0]["normalized_date"].split("-")
        return {
            "year": int(year), "month": int(month), "day": int(day),
            "reason": self.results[0]["reason"],
        }

    def chat(self, **kwargs):
        self.prompts.append(kwargs)
        return FakeResponse(json.dumps(self._reply()))


def test_valid_mixed_dates_need_no_ai(monkeypatch):
    import src.core.date_recovery as recovery

    def unexpected_ai_call(*args, **kwargs):
        raise AssertionError("Ollama should not be called for valid dates.")

    monkeypatch.setattr(recovery, "_request_ai_suggestions", unexpected_ai_call)

    calls = pd.DataFrame({
        "Dispatch Date": [
            "2026-01-15",
            "1/16/2026",
            "January 17, 2026",
        ]
    })

    result = analyze_dispatch_dates(calls)

    assert result["flagged_count"] == 0
    assert result["review_records"].empty
    assert not result["has_blocking_issues"]


def test_ambiguous_numeric_date_is_flagged_and_not_accepted():
    import src.core.date_recovery as recovery

    monkeypatch_settings = recovery.load_ai_settings
    recovery.load_ai_settings = lambda: {
        "enabled": True,
        "model": "test-model",
    }

    try:
        client = FakeOllama([
            {
                "row": 2,
                "normalized_date": "2026-03-04",
                "reason": "Possible interpretation",
            }
        ])

        calls = pd.DataFrame({
            "Dispatch Date": ["2026-01-15", "03/04/2026"]
        })

        result = analyze_dispatch_dates(calls, client=client)

        assert result["flagged_count"] == 1
        assert result["review_records"].iloc[0]["Issue"] == "AMBIGUOUS DATE"
        assert result["review_records"].iloc[0]["AI Suggested Date"] == ""
        assert calls.iloc[1]["Dispatch Date"] == "03/04/2026"
    finally:
        recovery.load_ai_settings = monkeypatch_settings


def test_unparseable_date_can_receive_validated_suggestion(monkeypatch):
    import src.core.date_recovery as recovery

    monkeypatch.setattr(
        recovery,
        "load_ai_settings",
        lambda: {"enabled": True, "model": "test-model"},
    )

    client = FakeOllama([
        {
            "row": 3,
            "normalized_date": "2026-01-15",
            "reason": "The supplied text clearly identifies January 15, 2026.",
        }
    ])

    calls = pd.DataFrame({
        "Dispatch Date": ["2026-01-15", "January 15th, 2026 (dispatch)"]
    })

    original = calls.copy(deep=True)
    result = analyze_dispatch_dates(calls, client=client)

    assert result["flagged_count"] == 1
    assert result["review_records"].iloc[0]["AI Suggested Date"] == "2026-01-15"
    assert result["review_records"].iloc[0]["Review Status"] == "NOT REVIEWED"
    pd.testing.assert_frame_equal(calls, original)


def test_invalid_ai_date_is_rejected(monkeypatch):
    import src.core.date_recovery as recovery

    monkeypatch.setattr(
        recovery,
        "load_ai_settings",
        lambda: {"enabled": True, "model": "test-model"},
    )

    client = FakeOllama([
        {
            "row": 2,
            "normalized_date": "2026-02-30",
            "reason": "Invalid date",
        }
    ])

    calls = pd.DataFrame({
        "Dispatch Date": ["2026-01-15", "unknown date"]
    })

    result = analyze_dispatch_dates(calls, client=client)

    assert result["review_records"].iloc[0]["AI Suggested Date"] == ""


def test_ai_date_not_supported_by_the_text_is_rejected(monkeypatch):
    import src.core.date_recovery as recovery

    monkeypatch.setattr(
        recovery,
        "load_ai_settings",
        lambda: {"enabled": True, "model": "test-model"},
    )
    client = FakeOllama([
        {"row": 2, "normalized_date": "2026-01-15", "reason": "Guess"}
    ])

    result = analyze_dispatch_dates(
        pd.DataFrame({"Dispatch Date": ["unknown date"]}), client=client
    )

    assert result["review_records"].iloc[0]["AI Suggested Date"] == ""


@pytest.mark.parametrize(("text", "suggested", "accepted"), [
    ("10/01/2026 01:26:29 EDST", "2026-10-01", True),
    ("10/01/2026 01:26:29 EDST", "2026-01-10", False),
    ("Thurs, 1 October 2026", "2026-10-01", True),
    ("Thurs, 1 October 2026", "2026-11-01", False),
    ("2026-10-01 at 0126", "2026-10-01", True),
])
def test_ai_date_must_restate_the_source_date(
    monkeypatch, text, suggested, accepted
):
    import src.core.date_recovery as recovery

    monkeypatch.setattr(
        recovery,
        "load_ai_settings",
        lambda: {"enabled": True, "model": "test-model"},
    )
    client = FakeOllama([
        {"row": 2, "normalized_date": suggested, "reason": ""}
    ])

    review = analyze_dispatch_dates(
        pd.DataFrame({"Dispatch Date": [text]}), client=client
    )["review_records"]

    assert review.iloc[0]["AI Suggested Date"] == (
        suggested if accepted else ""
    )


def test_blank_dates_are_never_sent_to_ai(monkeypatch):
    import src.core.date_recovery as recovery

    monkeypatch.setattr(
        recovery,
        "load_ai_settings",
        lambda: {"enabled": True, "model": "test-model"},
    )
    client = FakeOllama([])

    analyze_dispatch_dates(
        pd.DataFrame({"Dispatch Date": ["", None]}), client=client
    )

    assert client.prompts == []


def test_review_uses_source_row_and_original_text(monkeypatch):
    import src.core.date_recovery as recovery

    monkeypatch.setattr(
        recovery, "load_ai_settings", lambda: {"enabled": False}
    )

    review = analyze_dispatch_dates(pd.DataFrame({
        "Source Row": [7, 9],
        "Fnumber": ["", "00123"],
        "Dispatch Date": ["", ""],
        "Original Active Alert Received": ["10/01/2026 01:26 PDT", ""],
    }))["review_records"]

    assert review["Source Row"].tolist() == [7, 9]
    assert review["Original Date"].tolist() == ["10/01/2026 01:26 PDT", ""]
    assert review["Issue"].tolist() == ["UNPARSEABLE DATE", "MISSING DATE"]


def test_missing_date_is_flagged():
    calls = pd.DataFrame({
        "Dispatch Date": ["2026-01-15", None]
    })

    result = analyze_dispatch_dates(calls)

    assert result["flagged_count"] == 1
    assert result["review_records"].iloc[0]["Issue"] == "MISSING DATE"
