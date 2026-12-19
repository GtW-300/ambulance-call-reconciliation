import pandas as pd
import pytest

from src.processors.call_log_processor import load_call_log


def create_test_workbook(path, sheet_name="Responses", columns=None):
    if columns is None:
        columns = {
            "Incident Number": ["00123", "00124"],
            "Incident Location": ["10 Main Street", "20 Oak Avenue"],
            "Dispatch Date": ["2026-01-01", "2026-01-02"],
        }

    dataframe = pd.DataFrame(columns)

    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        dataframe.to_excel(writer, sheet_name=sheet_name, index=False)


def test_load_call_log(tmp_path):
    workbook = tmp_path / "test_call_log.xlsx"
    create_test_workbook(workbook)

    dataframe = load_call_log(workbook)

    assert len(dataframe) == 2
    assert "Incident Number" in dataframe.columns
    assert "Incident Location" in dataframe.columns


def test_incident_numbers_preserved_as_text(tmp_path):
    workbook = tmp_path / "test_call_log.xlsx"
    create_test_workbook(workbook)

    dataframe = load_call_log(workbook)

    assert dataframe["Incident Number"].iloc[0] == "00123"


def test_missing_required_column(tmp_path):
    workbook = tmp_path / "test_call_log.xlsx"

    columns = {
        "Incident Number": ["00123"],
        "Dispatch Date": ["2026-01-01"],
    }

    create_test_workbook(workbook, columns=columns)

    with pytest.raises(ValueError, match="Incident Location"):
        load_call_log(workbook)


def test_missing_file():
    with pytest.raises(FileNotFoundError):
        load_call_log("missing_call_log.xlsx")
