import pandas as pd
from openpyxl import load_workbook

from src.reports.excel_report import generate_excel_report


def test_excel_report_creates_all_sheets(tmp_path):
    calls = pd.DataFrame([
        {
            "Fnumber": "1001",
            "Active Alert Address": "123 MAIN ST",
            "Verified Municipality": "West Goshen",
            "Geographic Verification": "VERIFIED",
            "Covering Agency": "",
            "Dispatch Date": "2026-01-05",
            "Dispatch Date Source": "Active Alert received",
            "Original Active Alert Received": "2026-01-05 10:30:00",
            "Original Ops Dispatch Date": "2026-01-05 10:25:00",
            "Original Dispatch Date": "2026-01-05",
            "Date Recovery Status": "SOURCE DATE AVAILABLE",
        },
        {
            "Fnumber": "1002",
            "Active Alert Address": "456 OAK RD",
            "Verified Municipality": None,
            "Geographic Verification": "MANUAL REVIEW - ADDRESS VERIFICATION",
            "Covering Agency": "",
            "Dispatch Date": "2026-01-06",
        },
        {
            "Fnumber": "1003",
            "Active Alert Address": "789 ELM AVE",
            "Verified Municipality": "Outside Municipality",
            "Geographic Verification": "OUTSIDE APPROVED SERVICE AREA",
            "Covering Agency": "Example EMS",
            "Dispatch Date": "2026-01-07",
        },
    ])

    summary = pd.DataFrame([
        {
            "Municipality": "West Goshen",
            "Reporting Month": "2026-01",
            "Monthly Calls": 1,
            "Percentage of Verified Calls": 100.0,
            "Covering Calls": 0,
            "YTD Calls": 1,
        }
    ])

    exceptions = pd.DataFrame([
        {
            "Geographic Verification": "MANUAL REVIEW - ADDRESS VERIFICATION",
            "Call Count": 1,
        }
    ])

    output = tmp_path / "test_report.xlsx"

    generate_excel_report(
        calls,
        summary,
        exceptions,
        output,
    )

    assert output.exists()

    workbook = load_workbook(output, read_only=True)

    assert workbook.sheetnames == [
        "Municipality Summary",
        "Verified Call Records",
        "Exceptions",
        "Outside Service Area",
        "All Active Alert Records",
    ]
    assert workbook["All Active Alert Records"].max_row == 4

    verified_sheet = workbook["Verified Call Records"]
    assert verified_sheet.max_row == 2

    verified_headers = {
        cell.value: cell.column
        for cell in verified_sheet[1]
    }
    assert "Dispatch Date Source" in verified_headers
    assert "Original Active Alert Received" in verified_headers
    assert "Original Ops Dispatch Date" in verified_headers
    assert "Date Recovery Status" in verified_headers

    assert (
        verified_sheet.cell(
            2, verified_headers["Dispatch Date Source"]
        ).value
        == "Active Alert received"
    )
    assert (
        verified_sheet.cell(
            2, verified_headers["Original Active Alert Received"]
        ).value
        == "2026-01-05 10:30:00"
    )

    outside_sheet = workbook["Outside Service Area"]
    assert outside_sheet.max_row == 2

    workbook.close()


def test_excel_report_preserves_verified_fnumber(tmp_path):
    calls = pd.DataFrame([
        {
            "Fnumber": "001001",
            "Active Alert Address": "123 MAIN ST",
            "Verified Municipality": "West Goshen",
            "Geographic Verification": "VERIFIED",
            "Covering Agency": "",
            "Dispatch Date": "2026-01-05",
        }
    ])

    summary = pd.DataFrame()
    exceptions = pd.DataFrame()

    output = tmp_path / "leading_zero.xlsx"

    generate_excel_report(
        calls,
        summary,
        exceptions,
        output,
    )

    workbook = load_workbook(output, read_only=True)
    sheet = workbook["Verified Call Records"]

    assert sheet["A2"].value == "001001"

    workbook.close()

def test_excel_report_uses_detailed_exception_records(tmp_path):
    calls = pd.DataFrame([
        {
            "Fnumber": "1001",
            "Active Alert Address": "123 MAIN ST",
            "Verified Municipality": "West Goshen",
            "Geographic Verification": "VERIFIED",
            "Covering Agency": "",
            "Dispatch Date": "2026-01-05",
        }
    ])

    detailed = pd.DataFrame([
        {
            "Exception Type": "DUPLICATE CALL LOG FNUMBER",
            "Source": "Call Log",
            "Fnumber": "1001",
            "Address": "123 MAIN ST",
            "Dispatch Date": "2026-01-05",
            "Details": "Duplicate retained",
            "Geographic Verification": "VERIFIED",
            "Covering Agency": "",
        }
    ])

    output = tmp_path / "detailed_exceptions.xlsx"

    generate_excel_report(
        calls=calls,
        summary=pd.DataFrame(),
        exceptions=pd.DataFrame(),
        output_path=output,
        exception_records=detailed,
    )

    workbook = load_workbook(output, read_only=True)
    sheet = workbook["Exceptions"]

    assert sheet["A1"].value == "Exception Type"
    assert sheet["C2"].value == "1001"
    assert sheet["F2"].value == "Duplicate retained"

    workbook.close()
