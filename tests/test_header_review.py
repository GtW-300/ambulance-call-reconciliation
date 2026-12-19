import pandas as pd
import pytest

from src.processors.header_review import (
    map_headers_with_ai_review,
    format_header_error,
)


def test_ai_suggestion_is_not_automatically_applied(monkeypatch):
    def fake_suggestion(**kwargs):
        return {
            "suggestions": [{
                "original_header": "Mystery ID",
                "canonical_field": "Incident Number",
                "reason": "Possible incident identifier.",
                "status": "AI SUGGESTION - MANUAL REVIEW",
            }],
            "status": "AI SUGGESTION - MANUAL REVIEW",
        }

    monkeypatch.setattr(
        "src.processors.header_review.suggest_header_mapping",
        fake_suggestion,
    )

    dataframe = pd.DataFrame({
        "Call Location": ["123 Main Street"],
        "When dispatched": ["2026-01-01"],
        "Mystery ID": ["12345"],
    })

    result = map_headers_with_ai_review(
        dataframe,
        "call_log",
        ["Incident Number", "Incident Location", "Dispatch Date"],
    )

    assert "Mystery ID" in result.columns
    assert "Incident Number" not in result.columns
    assert len(result.attrs["ai_header_suggestions"]) == 1


def test_ai_suggestion_appears_in_manual_review_error(monkeypatch):
    monkeypatch.setattr(
        "src.processors.header_review.suggest_header_mapping",
        lambda **kwargs: {
            "suggestions": [{
                "original_header": "Mystery ID",
                "canonical_field": "Incident Number",
                "reason": "Possible incident identifier.",
            }],
            "status": "AI SUGGESTION - MANUAL REVIEW",
        },
    )

    dataframe = pd.DataFrame({
        "Call Location": ["123 Main Street"],
        "When dispatched": ["2026-01-01"],
        "Mystery ID": ["12345"],
    })

    result = map_headers_with_ai_review(
        dataframe,
        "call_log",
        ["Incident Number", "Incident Location", "Dispatch Date"],
    )

    error = format_header_error(
        "Call Log",
        ["Incident Number"],
        result,
    )

    assert "MANUAL REVIEW REQUIRED" in error
    assert "Mystery ID" in error
    assert "No AI suggestions were applied" in error


def test_known_headers_do_not_call_ai(monkeypatch):
    def unexpected_ai_call(**kwargs):
        raise AssertionError("AI should not be called for known headers.")

    monkeypatch.setattr(
        "src.processors.header_review.suggest_header_mapping",
        unexpected_ai_call,
    )

    dataframe = pd.DataFrame({
        "Incident Number": ["12345"],
        "Address": ["123 Main Street"],
        "Call Date": ["2026-01-01"],
    })

    result = map_headers_with_ai_review(
        dataframe,
        "call_log",
        ["Incident Number", "Incident Location", "Dispatch Date"],
    )

    assert "Incident Location" in result.columns
    assert "Dispatch Date" in result.columns
    assert result.attrs["ai_header_suggestions"] == []


def test_ops_report_exact_fnumber_is_still_required():
    dataframe = pd.DataFrame({
        "Response ID": ["12345"],
        "Covering Agency": ["Example EMS"],
    })

    with pytest.raises(ValueError, match="exact Fnumber column"):
        map_headers_with_ai_review(
            dataframe,
            "ops_report",
            [
                "EMS Response Number - eResponse.04",
                "Covering Other EMS Agency",
            ],
        )
