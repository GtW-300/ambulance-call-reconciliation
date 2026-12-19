import pandas as pd
import pytest

from src.processors.active_alert_processor import load_active_alert


def create_test_workbook(path, columns=None):
    if columns is None:
        columns = {
            "cad_code": ["00123", "00124"],
            "address": ["10 Main Street", "20 Oak Avenue"],
            "city": ["West Chester", "Downingtown"],
            "state": ["PA", "PA"],
            "lat": ["39.9600", "40.0060"],
            "lon": ["-75.6050", "-75.7030"],
        }

    dataframe = pd.DataFrame(columns)

    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        dataframe.to_excel(writer, sheet_name="Worksheet", index=False)


def test_load_active_alert(tmp_path):
    workbook = tmp_path / "test_active_alert.xlsx"
    create_test_workbook(workbook)

    dataframe = load_active_alert(workbook)

    assert len(dataframe) == 2
    assert "cad_code" in dataframe.columns
    assert "address" in dataframe.columns


def test_fnumber_preserved_as_text(tmp_path):
    workbook = tmp_path / "test_active_alert.xlsx"
    create_test_workbook(workbook)

    dataframe = load_active_alert(workbook)

    assert dataframe["cad_code"].iloc[0] == "00123"


def test_missing_required_column(tmp_path):
    workbook = tmp_path / "test_active_alert.xlsx"

    columns = {
        "cad_code": ["00123"],
        "address": ["10 Main Street"],
        "city": ["West Chester"],
        "state": ["PA"],
        "lat": ["39.9600"],
    }

    create_test_workbook(workbook, columns=columns)

    with pytest.raises(ValueError, match="lon"):
        load_active_alert(workbook)


def test_missing_file():
    with pytest.raises(FileNotFoundError):
        load_active_alert("missing_active_alert.xlsx")
