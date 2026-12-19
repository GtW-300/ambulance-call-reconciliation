from pathlib import Path

import pandas as pd

from src.core.config_loader import load_config
from src.processors.header_mapper import map_headers


def load_active_alert(file_path):
    """Load and validate the Active Alert worksheet."""
    config = load_config()
    file_settings = config["files"]

    sheet_name = "Worksheet"
    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"Active Alert file not found: {file_path}")

    dataframe = pd.read_excel(
        file_path,
        sheet_name=sheet_name,
        dtype=str,
    )

    dataframe = map_headers(dataframe, "active_alert")

    required_columns = [
        file_settings["active_alert_fnumber_column"],
        file_settings["active_alert_address_column"],
        "city",
        "state",
        file_settings["active_alert_latitude_column"],
        file_settings["active_alert_longitude_column"],
    ]

    missing_columns = [
        column for column in required_columns
        if column not in dataframe.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Active Alert file is missing required columns: {missing_columns}"
        )

    return dataframe