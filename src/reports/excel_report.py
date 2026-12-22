from pathlib import Path

import pandas as pd
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

from src.core.municipality_verifier import OUTSIDE_AREA_STATUSES
from src.core.reviews import items_table, tally


MASTER_COLUMNS = [
    "Source Row",
    "Fnumber",
    "Active Alert Address",
    "Active Alert City",
    "Active Alert State",
    "Active Alert Latitude",
    "Active Alert Longitude",
    "Dispatch Date",
    "Dispatch Date Source",
    "Date Recovery Status",
    "Original Active Alert Received",
    "Original Ops Dispatch Date",
    "Date Review Reason",
    "Call Count",
    "Active Alert Match",
    "Active Alert Duplicate",
    "Ops Report Match",
    "Ops Report Duplicate",
    "Ops Match Detail",
    "Covering Agency",
    "Verified Municipality",
    "Municipality Source",
    "Location Review Note",
    "AI Suggested Address",
    "Coordinate Verification",
    "Address Verification",
    "Geographic Verification",
]


def generate_excel_report(
    calls: pd.DataFrame,
    summary: pd.DataFrame,
    exceptions: pd.DataFrame,
    output_path: str | Path,
    exception_records: pd.DataFrame | None = None,
    review_items: list[dict] | None = None,
) -> Path:
    """Create the ambulance reconciliation Excel report."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    verified = calls[
        calls["Geographic Verification"] == "VERIFIED"
    ].copy()

    verified_columns = [
        "Fnumber",
        "Active Alert Address",
        "Verified Municipality",
        "Municipality Source",
        "Location Review Note",
        "Call Count",
        "Dispatch Date",
        "Dispatch Date Source",
        "Original Active Alert Received",
        "Original Ops Dispatch Date",
        "Original Dispatch Date",
        "Date Recovery Status",
    ]
    verified_records = verified[
        [column for column in verified_columns if column in verified.columns]
    ].rename(columns={"Active Alert Address": "Address"})

    outside = calls[
        calls["Geographic Verification"].isin(OUTSIDE_AREA_STATUSES)
    ].copy()

    outside_columns = [
        column for column in [
            "Fnumber",
            "Active Alert Address",
            "Verified Municipality",
            "Covering Agency",
            "Dispatch Date",
            "Dispatch Date Source",
            "Original Active Alert Received",
            "Original Ops Dispatch Date",
            "Original Dispatch Date",
            "Date Recovery Status",
            "Geographic Verification",
        ]
        if column in outside.columns
    ]

    outside_records = outside[outside_columns].copy()

    # Every Active Alert row, in source order, with its audit fields.
    master_records = calls[
        [column for column in MASTER_COLUMNS if column in calls.columns]
    ]

    exception_sheet = (
        exception_records if exception_records is not None else exceptions
    )

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        summary.to_excel(
            writer,
            sheet_name="Municipality Summary",
            index=False,
        )

        verified_records.to_excel(
            writer,
            sheet_name="Verified Call Records",
            index=False,
        )

        exception_sheet.to_excel(
            writer,
            sheet_name="Exceptions",
            index=False,
        )

        outside_records.to_excel(
            writer,
            sheet_name="Outside Service Area",
            index=False,
        )

        master_records.to_excel(
            writer,
            sheet_name="All Active Alert Records",
            index=False,
        )

        if review_items is not None:
            tally(review_items).to_excel(
                writer, sheet_name="Review Progress", index=False,
            )
            items_table(review_items).to_excel(
                writer, sheet_name="Review Items", index=False,
            )

        for worksheet in writer.book.worksheets:
            worksheet.freeze_panes = "A2"
            worksheet.auto_filter.ref = worksheet.dimensions

            for cell in worksheet[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill(
                    fill_type="solid",
                    fgColor="24476B",
                )
                cell.alignment = Alignment(
                    horizontal="center",
                    vertical="center",
                )

            for column_cells in worksheet.columns:
                max_length = max(
                    len(str(cell.value or ""))
                    for cell in column_cells
                )
                column_letter = get_column_letter(
                    column_cells[0].column
                )
                worksheet.column_dimensions[column_letter].width = min(
                    max(max_length + 2, 12),
                    45,
                )

    return output_path
