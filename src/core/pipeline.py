import geopandas as gpd
import pandas as pd

from src.core.reconciliation import reconcile_records
from src.core.geographic_verification import verify_call_geography


def process_ambulance_records(
    call_log: pd.DataFrame,
    active_alert: pd.DataFrame,
    ops_report: pd.DataFrame,
    boundaries: gpd.GeoDataFrame | None = None,
    address_reference: gpd.GeoDataFrame | None = None,
) -> dict[str, pd.DataFrame]:
    """
    Run Fnumber reconciliation followed by geographic verification.

    Optional preloaded GIS datasets can be supplied to avoid
    repeatedly loading large offline reference files.
    """

    results = reconcile_records(
        call_log=call_log,
        active_alert=active_alert,
        ops_report=ops_report,
    )

    results["reconciled_calls"] = verify_call_geography(
        reconciled_calls=results["reconciled_calls"],
        boundaries=boundaries,
        address_reference=address_reference,
    )

    return results
