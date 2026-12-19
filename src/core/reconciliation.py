import pandas as pd

from src.core.config_loader import load_config


def reconcile_records(
    call_log: pd.DataFrame,
    active_alert: pd.DataFrame,
    ops_report: pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    """
    Reconcile all three source files using exact normalized Fnumber matches.

    Every Call Log row is preserved.
    Duplicate records are retained and flagged.
    Ops agency information is accepted only when its Fnumber
    matches a unique Active Alert record.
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

    # Blank Fnumbers are not treated as duplicate identifiers.
    call_counts = (
        call_log.loc[
            call_log["_match_fnumber"].ne(""), "_match_fnumber"
        ].value_counts()
    )
    alert_counts = (
        active_alert.loc[
            active_alert["_match_fnumber"].ne(""), "_match_fnumber"
        ].value_counts()
    )
    ops_counts = (
        ops_report.loc[
            ops_report["_match_fnumber"].ne(""), "_match_fnumber"
        ].value_counts()
    )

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
        row["Call Log Fnumber Status"] = (
            "MISSING FNUMBER - MANUAL REVIEW"
            if not fnumber else "PRESENT"
        )
        row["Active Alert Match"] = "NO ACTIVE ALERT MATCH"
        row["Active Alert Duplicate"] = False
        row["Call Log Duplicate"] = (
            bool(fnumber) and call_counts.get(fnumber, 0) > 1
        )
        row["Ops Report Match"] = "UNKNOWN - MANUAL REVIEW"
        row["Ops Report Duplicate"] = False
        row["Covering Agency"] = ""

        if not fnumber:
            row["Active Alert Match"] = "MISSING FNUMBER - MANUAL REVIEW"

        elif alert_matches is not None:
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

                # Ops data is trusted only after a unique Active Alert match.
                if ops_matches is not None:
                    if len(ops_matches) == 1:
                        ops = ops_matches.iloc[0]
                        row["Ops Report Match"] = "MATCHED"
                        row["Covering Agency"] = str(
                            ops[agency_column]
                        ).strip()
                    else:
                        row["Ops Report Match"] = (
                            "DUPLICATE OPS REPORT - MANUAL REVIEW"
                        )
                        row["Ops Report Duplicate"] = True

            else:
                row["Active Alert Match"] = (
                    "DUPLICATE ACTIVE ALERT - MANUAL REVIEW"
                )
                row["Active Alert Duplicate"] = True

        reconciled_rows.append(row)

    reconciled = pd.DataFrame(reconciled_rows)

    # Active Alert records not represented in the Call Log.
    call_fnumbers = {
        value for value in call_log["_match_fnumber"] if value
    }

    unmatched_alert = active_alert[
        ~active_alert["_match_fnumber"].isin(call_fnumbers)
    ].copy()

    unmatched_alert["Review Reason"] = unmatched_alert[
        "_match_fnumber"
    ].map(
        lambda value: (
            "MISSING ACTIVE ALERT FNUMBER"
            if not value else "NO CALL LOG MATCH"
        )
    )
    unmatched_alert = unmatched_alert.drop(
        columns=["_match_fnumber"]
    )

    # Ops Report records that do not match any Active Alert Fnumber.
    alert_fnumbers = {
        value for value in active_alert["_match_fnumber"] if value
    }

    unmatched_ops = ops_report[
        ~ops_report["_match_fnumber"].isin(alert_fnumbers)
    ].copy()

    unmatched_ops["Review Reason"] = unmatched_ops[
        "_match_fnumber"
    ].map(
        lambda value: (
            "MISSING OPS FNUMBER"
            if not value else "NO ACTIVE ALERT FNUMBER MATCH"
        )
    )
    unmatched_ops = unmatched_ops.drop(
        columns=["_match_fnumber"]
    )

    # Preserve all duplicate source rows for manual review.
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
        "unmatched_ops_report": unmatched_ops,
        "duplicate_call_log": duplicate_call_log,
        "duplicate_active_alert": duplicate_active_alert,
        "duplicate_ops_report": duplicate_ops_report,
    }
