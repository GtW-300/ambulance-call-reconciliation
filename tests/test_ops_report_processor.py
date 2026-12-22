import pandas as pd
import pytest

from src.processors.ops_report_processor import load_ops_report


def create_test_csv(path, columns=None):
    if columns is None:
        columns = {
            "EMS Response Number - eResponse.04": ["00123", "00124"],
            "Covering Other EMS Agency": ["Example EMS", ""],
            "Unit Notified by Dispatch Date/Time - eTimes.03": [
                "2026-10-01 01:26:29", "",
            ],
        }

    pd.DataFrame(columns).to_csv(path, index=False)


def test_load_ops_report(tmp_path):
    csv_file = tmp_path / "test_ops_report.csv"
    create_test_csv(csv_file)

    dataframe = load_ops_report(csv_file)

    assert len(dataframe) == 2
    assert "EMS Response Number - eResponse.04" in dataframe.columns
    assert "Covering Other EMS Agency" in dataframe.columns


def test_fnumber_preserved_as_text(tmp_path):
    csv_file = tmp_path / "test_ops_report.csv"
    create_test_csv(csv_file)

    dataframe = load_ops_report(csv_file)

    assert dataframe["EMS Response Number - eResponse.04"].iloc[0] == "00123"


def test_covering_agency_name_preserved(tmp_path):
    csv_file = tmp_path / "test_ops_report.csv"
    create_test_csv(csv_file)

    dataframe = load_ops_report(csv_file)

    assert dataframe["Covering Other EMS Agency"].iloc[0] == "Example EMS"


def test_blank_covering_agency_preserved(tmp_path):
    csv_file = tmp_path / "test_ops_report.csv"
    create_test_csv(csv_file)

    dataframe = load_ops_report(csv_file)

    assert dataframe["Covering Other EMS Agency"].iloc[1] == ""


def test_missing_required_column(tmp_path):
    csv_file = tmp_path / "test_ops_report.csv"

    columns = {
        "EMS Response Number - eResponse.04": ["00123"],
    }

    create_test_csv(csv_file, columns=columns)

    with pytest.raises(ValueError, match="Covering Other EMS Agency"):
        load_ops_report(csv_file)


def test_missing_file():
    with pytest.raises(FileNotFoundError):
        load_ops_report("missing_ops_report.csv")
