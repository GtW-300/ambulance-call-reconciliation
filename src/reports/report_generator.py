
import pandas as pd

from src.core.config_loader import load_config
from src.core.source_dates import DATE_REVIEW_STATUS, pending_date_review


def generate_municipality_summary(
    calls: pd.DataFrame,
    historical_calls: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """
    Generate monthly and year-to-date municipality statistics.

    Only geographically verified calls in approved municipalities
    contribute to official totals. Call Count is the number of patients.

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

    # Records still awaiting date review never enter official totals.
    current = current[~pending_date_review(current)].copy()

    current["Dispatch Date"] = pd.to_datetime(
        current["Dispatch Date"],
        errors="coerce",
        format="mixed",
    )

    if current["Dispatch Date"].isna().any():
        invalid_count = int(current["Dispatch Date"].isna().sum())
        raise ValueError(
            f"{invalid_count} call(s) have an invalid Dispatch Date. "
            "Correct or review these records before generating official totals."
        )

    current = current.copy()

    current["Reporting Month"] = (
        current["Dispatch Date"].dt.to_period("M").astype(str)
    )

    current["Reporting Year"] = current["Dispatch Date"].dt.year

    # Records saved before Call Count existed count once.
    if "Call Count" not in current.columns:
        current["Call Count"] = 1

    current["Call Count"] = current["Call Count"].fillna(1).astype(int)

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

    monthly_totals = verified.groupby("Reporting Month")["Call Count"].sum()

    municipality_monthly = (
        verified.groupby(
            ["Verified Municipality", "Reporting Month", "Reporting Year"]
        )["Call Count"]
        .sum()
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
            * verified["Call Count"]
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


MISSING_F26 = "MISSING ACTIVE ALERT F26"

EXCEPTION_COLUMNS = [
    "Exception Type",
    "Source",
    "Fnumber",
    "Address",
    "Dispatch Date",
    "Details",
    "Geographic Verification",
    "Covering Agency",
    "Source Row",
    "Dispatch Date Source",
    "Original Active Alert Received",
    "Original Ops Dispatch Date",
]


def generate_exception_records(
    calls: pd.DataFrame,
    reconciliation_results: dict | None = None,
) -> pd.DataFrame:
    """Build an actionable, row-level register of reconciliation exceptions."""

    settings = load_config()["files"]
    received_column = settings["active_alert_received_column"]
    ops_date_column = settings["ops_report_dispatch_date_column"]
    ops_agency_column = settings["ops_report_covering_column"]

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
                     record.get("Incident Street Address - eScene.15", "")))
            ),
            "Dispatch Date": (
                dispatch_date if dispatch_date is not None
                else record.get("Dispatch Date", "")
            ),
            "Details": details,
            "Geographic Verification": record.get(
                "Geographic Verification", ""
            ),
            "Covering Agency": record.get(
                "Covering Agency", record.get(ops_agency_column, "")
            ),
            "Source Row": record.get("Source Row", ""),
            "Dispatch Date Source": record.get("Dispatch Date Source", ""),
            "Original Active Alert Received": record.get(
                "Original Active Alert Received",
                record.get(received_column, ""),
            ),
            "Original Ops Dispatch Date": record.get(
                "Original Ops Dispatch Date",
                record.get(ops_date_column, ""),
            ),
        })

    for _, call in calls.iterrows():
        record = call.to_dict()
        fnumber = record.get("Fnumber", "")

        if bool(record.get("Active Alert Duplicate", False)):
            add_exception(
                "DUPLICATE ACTIVE ALERT FNUMBER",
                "Active Alert",
                record,
                "Multiple Active Alert records share this Fnumber.",
            )

        if record.get("Date Recovery Status") == DATE_REVIEW_STATUS:
            add_exception(
                "DATE REVIEW REQUIRED",
                "Active Alert",
                record,
                "Neither Active Alert nor a unique Ops Report match has a "
                "usable date. Excluded from official totals.",
            )

        if record.get("Ops Report Match") != "MATCHED":
            add_exception(
                "OPS REPORT MATCH FAILURE",
                "Ops Report",
                record,
                " - ".join(
                    str(record[key])
                    for key in ("Ops Report Match", "Ops Match Detail")
                    if record.get(key)
                ) or "Unknown",
            )

        if record.get("Geographic Verification") != "VERIFIED":
            add_exception(
                "GEOGRAPHIC REVIEW",
                "Geographic Verification",
                record,
                str(record.get("Geographic Verification", "Unknown")),
            )

        elif record.get("Location Review Note"):
            add_exception(
                "LOCATION CHECK - COUNTED",
                "Geographic Verification",
                record,
                record["Location Review Note"],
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
            reason = str(record.get("Review Reason", exception_type))
            add_exception(
                reason if reason == MISSING_F26 else exception_type,
                source,
                record,
                reason,
            )

    return pd.DataFrame(rows, columns=EXCEPTION_COLUMNS)
