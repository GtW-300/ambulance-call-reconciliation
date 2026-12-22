from pathlib import Path

import pandas as pd

from src.core.config_loader import load_config
from src.processors.header_review import (
    map_headers_with_ai_review,
    format_header_error,
)


def load_active_alert(file_path):
    """Load, review, and validate the Active Alert worksheet."""
    config = load_config()
    file_settings = config["files"]

    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"Active Alert file not found: {file_path}")

    dataframe = pd.read_excel(
        file_path,
        sheet_name="Worksheet",
        dtype=str,
        keep_default_na=False,
    )

    required_columns = [
        file_settings["active_alert_fnumber_column"],
        file_settings["active_alert_received_column"],
        file_settings["active_alert_address_column"],
        "city",
        "state",
        file_settings["active_alert_latitude_column"],
        file_settings["active_alert_longitude_column"],
    ]

    dataframe = map_headers_with_ai_review(
        dataframe,
        "active_alert",
        required_columns,
    )

    missing = [
        column for column in required_columns
        if column not in dataframe.columns
    ]

    if missing:
        raise ValueError(
            format_header_error("Active Alert", missing, dataframe)
        )

    return dataframe
