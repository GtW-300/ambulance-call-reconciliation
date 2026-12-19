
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
import pandas as pd


EXCEPTION_COLUMNS = [
    "Exception Type",
    "Source",
    "Fnumber",
    "Address",
    "Dispatch Date",
    "Details",
    "Geographic Verification",
    "Covering Agency",
]


def generate_exception_records(
    calls: pd.DataFrame,
    reconciliation_results: dict | None = None,
) -> pd.DataFrame:
    """Build an actionable, row-level register of reconciliation exceptions."""

    rows = []

    def add_exception(
        exception_type,
        source,
        record=None,
        details="",
        fnumber=None,
        address=None,
        dispatch_date=None,
    ):
        record = record if isinstance(record, dict) else {}

        rows.append({
            "Exception Type": exception_type,
            "Source": source,
            "Fnumber": (
                fnumber if fnumber is not None
                else record.get("Fnumber", record.get("cad_code",
                     record.get("Incident Number",
                     record.get("EMS Response Number - eResponse.04", ""))))
            ),
            "Address": (
                address if address is not None
                else record.get("Active Alert Address",
                     record.get("address",
                     record.get("Incident Location", "")))
            ),
            "Dispatch Date": (
                dispatch_date if dispatch_date is not None
                else record.get("Dispatch Date", "")
            ),
            "Details": details,
            "Geographic Verification": record.get(
                "Geographic Verification", ""
            ),
            "Covering Agency": record.get("Covering Agency", ""),
        })

    for _, call in calls.iterrows():
        record = call.to_dict()
        fnumber = record.get("Fnumber", "")

        if record.get("Call Log Fnumber Status") == (
            "MISSING FNUMBER - MANUAL REVIEW"
        ):
            add_exception(
                "MISSING FNUMBER",
                "Call Log",
                record,
                "Call Log record has no Fnumber.",
            )

        if record.get("Active Alert Match") != "MATCHED":
            add_exception(
                "ACTIVE ALERT MATCH FAILURE",
                "Call Log / Active Alert",
                record,
                str(record.get("Active Alert Match", "No match")),
            )

        if bool(record.get("Call Log Duplicate", False)):
            add_exception(
                "DUPLICATE CALL LOG FNUMBER",
                "Call Log",
                record,
                "This Fnumber occurs multiple times. Every call row is retained.",
            )

        if bool(record.get("Active Alert Duplicate", False)):
            add_exception(
                "DUPLICATE ACTIVE ALERT FNUMBER",
                "Active Alert",
                record,
                "Multiple Active Alert records share this Fnumber.",
            )

        if record.get("Ops Report Match") != "MATCHED":
            add_exception(
                "OPS REPORT MATCH FAILURE",
                "Ops Report",
                record,
                str(record.get("Ops Report Match", "Unknown")),
            )

        if record.get("Geographic Verification") != "VERIFIED":
            add_exception(
                "GEOGRAPHIC REVIEW",
                "Geographic Verification",
                record,
                str(record.get("Geographic Verification", "Unknown")),
            )

    results = reconciliation_results or {}

    source_exceptions = [
        ("unmatched_active_alert", "UNMATCHED ACTIVE ALERT RECORD", "Active Alert"),
        ("unmatched_ops_report", "UNMATCHED OPS REPORT RECORD", "Ops Report"),
        ("duplicate_active_alert", "DUPLICATE ACTIVE ALERT SOURCE ROW", "Active Alert"),
        ("duplicate_ops_report", "DUPLICATE OPS REPORT SOURCE ROW", "Ops Report"),
    ]

    for result_key, exception_type, source in source_exceptions:
        frame = results.get(result_key)

        if frame is None or frame.empty:
            continue

        for _, source_row in frame.iterrows():
            record = source_row.to_dict()
            add_exception(
                exception_type,
                source,
                record,
                str(record.get("Review Reason", exception_type)),
            )

    return pd.DataFrame(rows, columns=EXCEPTION_COLUMNS)
