import pandas as pd

from src.core.config_loader import load_config


def reconcile_records(
    call_log: pd.DataFrame,
    active_alert: pd.DataFrame,
    ops_report: pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    """
    Match Call Log and Ops Report records against Active Alert.

    Every Call Log row is retained. Duplicate and unmatched records
    are flagged rather than silently removed or reassigned.
    """

    config = load_config()
    settings = config["files"]

    call_fnumber = settings["call_log_fnumber_column"]
    alert_fnumber = settings["active_alert_fnumber_column"]
    ops_fnumber = settings["ops_report_fnumber_column"]
    agency_column = settings["ops_report_covering_column"]

    call_log = call_log.copy()
    active_alert = active_alert.copy()
    ops_report = ops_report.copy()

    # Normalize Fnumbers for matching without changing source values.
    def normalize_fnumber(value):
        if pd.isna(value):
            return ""
        return str(value).strip()

    call_log["_match_fnumber"] = call_log[call_fnumber].map(
        normalize_fnumber
    )
    active_alert["_match_fnumber"] = active_alert[alert_fnumber].map(
        normalize_fnumber
    )
    ops_report["_match_fnumber"] = ops_report[ops_fnumber].map(
        normalize_fnumber
    )

    # Count occurrences within each source file.
    call_counts = call_log["_match_fnumber"].value_counts()
    alert_counts = active_alert["_match_fnumber"].value_counts()
    ops_counts = ops_report["_match_fnumber"].value_counts()

    # Build lookup groups. Lists preserve duplicate records.
    alert_groups = {
        fnumber: group
        for fnumber, group in active_alert.groupby("_match_fnumber")
        if fnumber
    }

    ops_groups = {
        fnumber: group
        for fnumber, group in ops_report.groupby("_match_fnumber")
        if fnumber
    }

    reconciled_rows = []

    for _, call in call_log.iterrows():
        fnumber = call["_match_fnumber"]

        alert_matches = alert_groups.get(fnumber)
        ops_matches = ops_groups.get(fnumber)

        row = call.drop(labels=["_match_fnumber"]).to_dict()

        row["Fnumber"] = fnumber
        row["Active Alert Match"] = "NO ACTIVE ALERT MATCH"
        row["Active Alert Duplicate"] = False
        row["Call Log Duplicate"] = (
            bool(fnumber) and call_counts.get(fnumber, 0) > 1
        )
        row["Ops Report Match"] = "UNKNOWN - MANUAL REVIEW"
        row["Ops Report Duplicate"] = False
        row["Covering Agency"] = ""

        if alert_matches is not None:
            if len(alert_matches) == 1:
                alert = alert_matches.iloc[0]

                row["Active Alert Match"] = "MATCHED"
                row["Active Alert Address"] = alert[
                    settings["active_alert_address_column"]
                ]
                row["Active Alert Latitude"] = alert[
                    settings["active_alert_latitude_column"]
                ]
                row["Active Alert Longitude"] = alert[
                    settings["active_alert_longitude_column"]
                ]
                row["Active Alert City"] = alert["city"]
                row["Active Alert State"] = alert["state"]

            else:
                row["Active Alert Match"] = (
                    "DUPLICATE ACTIVE ALERT - MANUAL REVIEW"
                )
                row["Active Alert Duplicate"] = True

        if ops_matches is not None:
            if len(ops_matches) == 1:
                ops = ops_matches.iloc[0]
                agency = str(ops[agency_column]).strip()

                row["Ops Report Match"] = "MATCHED"
                row["Covering Agency"] = agency

            else:
                row["Ops Report Match"] = (
                    "DUPLICATE OPS REPORT - MANUAL REVIEW"
                )
                row["Ops Report Duplicate"] = True

        reconciled_rows.append(row)

    reconciled = pd.DataFrame(reconciled_rows)

    # Active Alert records not represented in the Call Log.
    call_fnumbers = set(
        value for value in call_log["_match_fnumber"] if value
    )

    unmatched_alert = active_alert[
        ~active_alert["_match_fnumber"].isin(call_fnumbers)
    ].copy()

    unmatched_alert = unmatched_alert.drop(columns=["_match_fnumber"])

    # Return duplicate source records separately for review.
    duplicate_call_log = call_log[
        call_log["_match_fnumber"].isin(
            call_counts[call_counts > 1].index
        )
    ].drop(columns=["_match_fnumber"])

    duplicate_active_alert = active_alert[
        active_alert["_match_fnumber"].isin(
            alert_counts[alert_counts > 1].index
        )
    ].drop(columns=["_match_fnumber"])

    duplicate_ops_report = ops_report[
        ops_report["_match_fnumber"].isin(
            ops_counts[ops_counts > 1].index
        )
    ].drop(columns=["_match_fnumber"])

    return {
        "reconciled_calls": reconciled,
        "unmatched_active_alert": unmatched_alert,
        "duplicate_call_log": duplicate_call_log,
        "duplicate_active_alert": duplicate_active_alert,
        "duplicate_ops_report": duplicate_ops_report,
    }

