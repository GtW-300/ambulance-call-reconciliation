import pandas as pd

from src.core.config_loader import load_config
from src.core.source_dates import (
    ACTIVE_ALERT_DATE_SOURCE,
    DATE_REVIEW_SOURCE,
    DATE_REVIEW_STATUS,
    OPS_DATE_SOURCE,
    normalize_source_date,
)


def reconcile_records(
    call_log: pd.DataFrame,
    active_alert: pd.DataFrame,
    ops_report: pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    """
    Active Alert is the master incident population.

    Ops Report supplements records only when the F26 identifier
    has exactly one match in each source.

    Call Log is retained as an input but is not used for matching
    or assigning incident data.

    Source Row is the Active Alert worksheet row. It identifies a record
    even when the F26 is blank or duplicated.
    """

    config = load_config()
    settings = config["files"]

    alert_fnumber = settings["active_alert_fnumber_column"]
    ops_fnumber = settings["ops_report_fnumber_column"]
    agency_column = settings["ops_report_covering_column"]

    alert_address = settings["active_alert_address_column"]
    alert_latitude = settings["active_alert_latitude_column"]
    alert_longitude = settings["active_alert_longitude_column"]

    alert = active_alert.copy().reset_index(drop=True)
    ops = ops_report.copy().reset_index(drop=True)

    received_column = settings["active_alert_received_column"]
    ops_date_column = settings["ops_report_dispatch_date_column"]

    # Row 1 of the worksheet holds the headers.
    alert["Source Row"] = range(2, len(alert) + 2)

    def identifier(value):
        if pd.isna(value):
            return ""
        return str(value).strip()

    alert["_f26"] = alert[alert_fnumber].map(identifier)
    ops["_f26"] = ops[ops_fnumber].map(identifier)

    alert_counts = alert.loc[
        alert["_f26"].ne(""), "_f26"
    ].value_counts()

    ops_counts = ops.loc[
        ops["_f26"].ne(""), "_f26"
    ].value_counts()

    ops_groups = {
        key: group
        for key, group in ops.groupby("_f26", sort=False)
        if key
    }

    rows = []

    for _, source in alert.iterrows():
        f26 = source["_f26"]
        alert_duplicate = bool(
            f26 and alert_counts.get(f26, 0) > 1
        )

        row = source.drop(labels=["_f26"]).to_dict()

        row["Fnumber"] = f26
        row["Active Alert Match"] = (
            "MISSING F26 - MANUAL REVIEW"
            if not f26
            else "DUPLICATE ACTIVE ALERT - MANUAL REVIEW"
            if alert_duplicate
            else "MASTER RECORD"
        )
        row["Active Alert Duplicate"] = alert_duplicate
        row["Call Log Duplicate"] = False
        row["Ops Report Match"] = "UNKNOWN - MANUAL REVIEW"
        row["Ops Report Duplicate"] = bool(
            f26 and ops_counts.get(f26, 0) > 1
        )
        row["Covering Agency"] = ""

        # Each Ops entry is one patient, and each patient counts as a call.
        # Repeated Active Alert rows are already counted one by one.
        row["Call Count"] = (
            1 if alert_duplicate else max(1, int(ops_counts.get(f26, 0)))
        )

        row["Active Alert Address"] = source.get(alert_address, "")
        row["Active Alert Latitude"] = source.get(alert_latitude)
        row["Active Alert Longitude"] = source.get(alert_longitude)
        row["Active Alert City"] = source.get("city", "")
        row["Active Alert State"] = source.get("state", "")

        # Active Alert received is the primary date source.
        received_value = source.get(received_column)
        dispatch_date = normalize_source_date(received_value)

        row["Original Active Alert Received"] = received_value
        row["Original Ops Dispatch Date"] = ""
        row["Dispatch Date"] = dispatch_date or ""
        row["Dispatch Date Source"] = (
            ACTIVE_ALERT_DATE_SOURCE if dispatch_date else DATE_REVIEW_SOURCE
        )
        row["Date Recovery Status"] = (
            "SOURCE DATE AVAILABLE" if dispatch_date else DATE_REVIEW_STATUS
        )

        # Ops data is usable only for a unique F26 match in both files.
        matches = ops_groups.get(f26) if f26 else None

        if not f26:
            row["Ops Match Detail"] = "Active Alert F26 is missing."

        elif alert_duplicate:
            row["Ops Match Detail"] = (
                "Active Alert F26 is duplicated; Ops data was not attached."
            )

        elif matches is None:
            row["Ops Match Detail"] = "No Ops Report record has this F26."

        else:
            if len(matches) == 1:
                ops_row = matches.iloc[0]

                row["Ops Report Match"] = "MATCHED"
                row["Ops Match Detail"] = "Unique F26 match."
                agency = ops_row.get(agency_column, "")
                row["Covering Agency"] = (
                    "" if pd.isna(agency) else str(agency).strip()
                )

                ops_date_value = ops_row.get(ops_date_column)
                row["Original Ops Dispatch Date"] = ops_date_value

                if not dispatch_date:
                    fallback_date = normalize_source_date(ops_date_value)

                    if fallback_date:
                        row["Dispatch Date"] = fallback_date
                        row["Dispatch Date Source"] = OPS_DATE_SOURCE
                        row["Date Recovery Status"] = (
                            "SOURCE DATE AVAILABLE - OPS FALLBACK"
                        )
            else:
                row["Ops Report Match"] = (
                    "DUPLICATE OPS REPORT - MANUAL REVIEW"
                )
                row["Ops Match Detail"] = (
                    "Ops Report F26 is duplicated; Ops data was not attached."
                )

        rows.append(row)

    reconciled = pd.DataFrame(rows)

    # Active Alert records with missing F26 identifiers are retained
    # in the master list and separately exposed for review.
    missing_alert_ids = alert[
        alert["_f26"].eq("")
    ].drop(columns=["_f26"]).copy()

    missing_alert_ids["Review Reason"] = "MISSING ACTIVE ALERT F26"

    duplicate_alert = alert[
        alert["_f26"].isin(
            alert_counts[alert_counts > 1].index
        )
    ].drop(columns=["_f26"]).copy()

    duplicate_ops = ops[
        ops["_f26"].isin(
            ops_counts[ops_counts > 1].index
        )
    ].drop(columns=["_f26"]).copy()

    # Ops rows without a corresponding Active Alert F26 are retained
    # as source exceptions. No identifier conversions are attempted.
    alert_ids = set(alert.loc[alert["_f26"].ne(""), "_f26"])

    unmatched_ops = ops[
        ~ops["_f26"].isin(alert_ids)
    ].drop(columns=["_f26"]).copy()

    unmatched_ops["Review Reason"] = unmatched_ops[
        ops_fnumber
    ].map(
        lambda value: (
            "MISSING OPS F26"
            if not identifier(value)
            else "NO ACTIVE ALERT F26 MATCH"
        )
    )

    return {
        "reconciled_calls": reconciled,
        "unmatched_active_alert": missing_alert_ids,
        "unmatched_ops_report": unmatched_ops,
        "duplicate_call_log": pd.DataFrame(),
        "duplicate_active_alert": duplicate_alert,
        "duplicate_ops_report": duplicate_ops,
    }

