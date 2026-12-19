
import pandas as pd

from src.core.config_loader import load_config


def generate_municipality_summary(
    calls: pd.DataFrame,
    historical_calls: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """
    Generate monthly and year-to-date municipality statistics.

    Only geographically verified calls in approved municipalities
    contribute to official totals.

    Historical calls can be supplied from the local database.
    YTD totals reset at the beginning of each calendar year.
    """

    config = load_config()
    municipalities = config["reporting"]["approved_municipalities"]

    required = {
        "Verified Municipality",
        "Geographic Verification",
        "Dispatch Date",
        "Covering Agency",
    }

    missing = required - set(calls.columns)

    if missing:
        raise ValueError(
            f"Calls are missing reporting columns: {sorted(missing)}"
        )

    current = calls.copy()

    if historical_calls is not None and not historical_calls.empty:
        current = pd.concat(
            [historical_calls, current],
            ignore_index=True,
        )

    current["Dispatch Date"] = pd.to_datetime(
        current["Dispatch Date"],
        errors="coerce",
    )

    current = current.dropna(subset=["Dispatch Date"]).copy()

    current["Reporting Month"] = (
        current["Dispatch Date"].dt.to_period("M").astype(str)
    )

    current["Reporting Year"] = current["Dispatch Date"].dt.year

    verified = current[
        (current["Geographic Verification"] == "VERIFIED")
        & (current["Verified Municipality"].isin(municipalities))
    ].copy()

    if verified.empty:
        return pd.DataFrame(columns=[
            "Municipality",
            "Reporting Month",
            "Monthly Calls",
            "Percentage of Verified Calls",
            "Covering Calls",
            "YTD Calls",
        ])

    monthly_totals = verified.groupby("Reporting Month").size()

    municipality_monthly = (
        verified.groupby(
            ["Verified Municipality", "Reporting Month", "Reporting Year"]
        )
        .size()
        .rename("Monthly Calls")
    )

    covering_monthly = (
        verified.assign(
            Is_Covering=(
                verified["Covering Agency"]
                .fillna("")
                .astype(str)
                .str.strip()
                .ne("")
            )
        )
        .groupby(
            ["Verified Municipality", "Reporting Month", "Reporting Year"]
        )["Is_Covering"]
        .sum()
        .rename("Covering Calls")
    )

    summary = pd.concat(
        [municipality_monthly, covering_monthly],
        axis=1,
    ).fillna(0)

    summary["Percentage of Verified Calls"] = (
        summary["Monthly Calls"]
        / summary.index.get_level_values("Reporting Month").map(
            monthly_totals
        )
        * 100
    )

    summary = summary.reset_index()

    summary["Municipality"] = summary["Verified Municipality"]
    summary = summary.drop(columns=["Verified Municipality"])

    summary["Monthly Calls"] = summary["Monthly Calls"].astype(int)
    summary["Covering Calls"] = summary["Covering Calls"].astype(int)

    summary = summary.sort_values(
        ["Reporting Year", "Reporting Month", "Municipality"]
    ).reset_index(drop=True)

    summary["YTD Calls"] = (
        summary.groupby(
            ["Reporting Year", "Municipality"]
        )["Monthly Calls"].cumsum()
    )

    return summary.drop(columns=["Reporting Year"])


def generate_exception_summary(calls: pd.DataFrame) -> pd.DataFrame:
    """Summarize calls requiring manual review or outside-area handling."""

    if "Geographic Verification" not in calls.columns:
        raise ValueError(
            "Calls are missing the Geographic Verification column."
        )

    return (
        calls.groupby("Geographic Verification")
        .size()
        .reset_index(name="Call Count")
        .sort_values("Call Count", ascending=False)
        .reset_index(drop=True)
    )
