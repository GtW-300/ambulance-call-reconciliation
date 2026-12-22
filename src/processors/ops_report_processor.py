from pathlib import Path

import pandas as pd

from src.core.config_loader import load_config
from src.processors.header_review import (
    map_headers_with_ai_review,
    format_header_error,
)


def load_ops_report(file_path):
    """Load, review, and validate the Ops Report CSV."""
    config = load_config()
    file_settings = config["files"]

    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"Ops Report file not found: {file_path}")

    dataframe = pd.read_csv(
        file_path,
        dtype=str,
        keep_default_na=False,
        encoding="utf-8-sig",
    )

    # This call enforces the exact Ops Report Fnumber header.
    # AI cannot substitute or remap this field.
    required_columns = [
        file_settings["ops_report_fnumber_column"],
        file_settings["ops_report_covering_column"],
        file_settings["ops_report_dispatch_date_column"],
    ]

    dataframe = map_headers_with_ai_review(
        dataframe,
        "ops_report",
        required_columns,
    )

    missing = [
        column for column in required_columns
        if column not in dataframe.columns
    ]

    if missing:
        raise ValueError(
            format_header_error("Ops Report", missing, dataframe)
        )

    return dataframe
