from pathlib import Path

import pandas as pd

from src.core.config_loader import load_config


def load_active_alert(file_path: str | Path) -> pd.DataFrame:
    """Load and validate the Active Alert worksheet."""

    config = load_config()
    file_settings = config["files"]

    required_columns = [
        file_settings["active_alert_fnumber_column"],
        file_settings["active_alert_address_column"],
        "city",
        "state",
        file_settings["active_alert_latitude_column"],
        file_settings["active_alert_longitude_column"],
    ]

    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(
            f"Active Alert file not found: {file_path}"
        )

    dataframe = pd.read_excel(
        file_path,
        sheet_name="Worksheet",
        dtype=str,
    )

    missing_columns = [
        column for column in required_columns
        if column not in dataframe.columns
    ]

    if missing_columns:
        raise ValueError(
            "Active Alert is missing required columns: "
            + ", ".join(missing_columns)
        )

    return dataframe


if __name__ == "__main__":
    print("Active Alert processor loaded successfully.")
