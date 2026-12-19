from pathlib import Path

import pandas as pd

from src.core.config_loader import load_config
from src.processors.header_review import (
    map_headers_with_ai_review,
    format_header_error,
)


def load_call_log(file_path: str | Path) -> pd.DataFrame:
    """Load, review, and validate the Call Log worksheet."""
    config = load_config()
    file_settings = config["files"]

    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"Call Log file not found: {file_path}")

    dataframe = pd.read_excel(
        file_path,
        sheet_name=file_settings["call_log_sheet"],
        dtype=str,
    )

    required_columns = [
        file_settings["call_log_fnumber_column"],
        file_settings["call_log_address_column"],
        "Dispatch Date",
    ]

    dataframe = map_headers_with_ai_review(
        dataframe,
        "call_log",
        required_columns,
    )

    missing = [
        column for column in required_columns
        if column not in dataframe.columns
    ]

    if missing:
        raise ValueError(
            format_header_error("Call Log", missing, dataframe)
        )

    return dataframe


if __name__ == "__main__":
    print("Call Log processor loaded successfully.")
