from pathlib import Path

import pandas as pd

from src.core.config_loader import load_config


def load_ops_report(file_path: str | Path) -> pd.DataFrame:
    """Load and validate the Ops Report CSV."""

    config = load_config()
    file_settings = config["files"]

    required_columns = [
        file_settings["ops_report_fnumber_column"],
        file_settings["ops_report_covering_column"],
    ]

    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(
            f"Ops Report file not found: {file_path}"
        )

    dataframe = pd.read_csv(
        file_path,
        dtype=str,
        keep_default_na=False,
        encoding="utf-8-sig",
    )

    missing_columns = [
        column for column in required_columns
        if column not in dataframe.columns
    ]

    if missing_columns:
        raise ValueError(
            "Ops Report is missing required columns: "
            + ", ".join(missing_columns)
        )

    return dataframe


if __name__ == "__main__":
    print("Ops Report processor loaded successfully.")
