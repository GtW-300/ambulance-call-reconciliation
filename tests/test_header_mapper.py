import pandas as pd
import pytest

from src.processors.header_mapper import map_headers


def test_call_log_header_variations():
    dataframe = pd.DataFrame(columns=[
        "Incident #",
        "Address",
        "Call Date",
    ])

    result = map_headers(dataframe, "call_log")

    assert "Incident Number" in result.columns
    assert "Incident Location" in result.columns
    assert "Dispatch Date" in result.columns


def test_active_alert_header_variations():
    dataframe = pd.DataFrame(columns=[
        "CAD Number",
        "Street Address",
        "Municipality",
        "State Code",
        "Latitude",
        "Longitude",
    ])

    result = map_headers(dataframe, "active_alert")

    assert "cad_code" in result.columns
    assert "address" in result.columns
    assert "city" in result.columns
    assert "state" in result.columns
    assert "lat" in result.columns
    assert "lon" in result.columns


def test_ops_report_fnumber_must_be_exact():
    dataframe = pd.DataFrame(columns=[
        "EMS Response Number",
        "Covering Agency",
    ])

    with pytest.raises(ValueError, match="exact Fnumber column"):
        map_headers(dataframe, "ops_report")


def test_ops_report_covering_header_can_vary():
    dataframe = pd.DataFrame(columns=[
        "EMS Response Number - eResponse.04",
        "Covering Agency",
    ])

    result = map_headers(dataframe, "ops_report")

    assert "EMS Response Number - eResponse.04" in result.columns
    assert "Covering Other EMS Agency" in result.columns


def test_original_headers_are_preserved_in_metadata():
    dataframe = pd.DataFrame(columns=[
        "Incident #",
        "Address",
        "Call Date",
    ])

    result = map_headers(dataframe, "call_log")

    assert result.attrs["original_headers"] == [
        "Incident #",
        "Address",
        "Call Date",
    ]


def test_ambiguous_headers_are_rejected():
    dataframe = pd.DataFrame(columns=[
        "Incident Number",
        "Incident #",
        "Address",
        "Dispatch Date",
    ])

    with pytest.raises(ValueError, match="Ambiguous headers"):
        map_headers(dataframe, "call_log")


def test_unknown_source_is_rejected():
    with pytest.raises(ValueError, match="Unknown source"):
        map_headers(pd.DataFrame(), "unknown")
