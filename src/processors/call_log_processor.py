from pathlib import Path

import pandas as pd

from src.core.config_loader import load_config
from src.processors.header_mapper import map_headers


def load_call_log(file_path: str | Path) -> pd.DataFrame:
    """Load, normalize headers, and validate the Call Log worksheet."""

    config = load_config()
    file_settings = config["files"]

    sheet_name = file_settings["call_log_sheet"]

    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"Call Log file not found: {file_path}")

    dataframe = pd.read_excel(
        file_path,
        sheet_name=sheet_name,
        dtype=str,
    )

    dataframe = map_headers(dataframe, "call_log")

    required_columns = [
        file_settings["call_log_fnumber_column"],
        file_settings["call_log_address_column"],
        "Dispatch Date",
    ]

    missing_columns = [
        column for column in required_columns
        if column not in dataframe.columns
    ]

    if missing_columns:
        raise ValueError(
            "Call Log is missing required columns: "
            + ", ".join(missing_columns)
        )

    return dataframe


if __name__ == "__main__":
    print("Call Log processor loaded successfully.")
