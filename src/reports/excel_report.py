from pathlib import Path

import pandas as pd
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter


def generate_excel_report(
    calls: pd.DataFrame,
    summary: pd.DataFrame,
    exceptions: pd.DataFrame,
    output_path: str | Path,
    exception_records: pd.DataFrame | None = None,
) -> Path:
    """Create the ambulance reconciliation Excel report."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    verified = calls[
        calls["Geographic Verification"] == "VERIFIED"
    ].copy()

    verified_records = pd.DataFrame({
        "Fnumber": verified.get("Fnumber"),
        "Address": verified.get("Active Alert Address"),
        "Municipality": verified.get("Verified Municipality"),
        "Dispatch Date": verified.get("Dispatch Date"),
    })

    outside = calls[
        calls["Geographic Verification"].isin([
            "OUTSIDE APPROVED SERVICE AREA",
            "OUTSIDE AVAILABLE COUNTY BOUNDARIES",
        ])
    ].copy()

    outside_columns = [
        column for column in [
            "Fnumber",
            "Active Alert Address",
            "Verified Municipality",
            "Covering Agency",
            "Dispatch Date",
            "Geographic Verification",
        ]
        if column in outside.columns
    ]

    outside_records = outside[outside_columns].copy()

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
