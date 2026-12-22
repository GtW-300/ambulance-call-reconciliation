import tkinter as tk

import pytest

from src.core import reviews
from tests.test_application_service import mock_gis  # noqa: F401
from tests.test_reviews import ROWS, run_import  # noqa: F401


@pytest.fixture
def center(run_import, tmp_path):  # noqa: F811
    from src.ui.main_window import REVIEW_PAGE, AmbulanceReconciliationApp

    run_import(ROWS, "first")

    try:
        app = AmbulanceReconciliationApp(tmp_path / "history.db")
    except tk.TclError as error:
        pytest.skip(f"No display: {error}")

    app.attributes("-alpha", 0)
    app.show_page(REVIEW_PAGE)
    app.update()
    yield app.review_center
    app.destroy()


def test_reviewing_updates_the_tally_and_moves_on(center):
    tab = center.winfo_toplevel().tabs["Review Center"]
    assert center.headline.cget("text") == "0 of 5 reviewed"
    assert tab.cget("text") == "Review Center (5)"

    # A name is required, and the message says so.
    center._fill("2026-10-05")
    center.save()
    assert "name" in center.message.cget("text")

    center.reviewer.insert(0, "Pat")
    center.save()
    assert center.headline.cget("text") == "1 of 5 reviewed"
    assert tab.cget("text") == "Review Center (4)"
    assert center.selected_item()["kind"] == reviews.LOCATION

    # Saving without choosing a municipality decides nothing.
    center.save()
    assert center.headline.cget("text") == "1 of 5 reviewed"

    center._select_status("Reviewed")
    center.reopen()
    assert center.headline.cget("text") == "0 of 5 reviewed"


def test_filters_and_layout_follow_the_window(center):
    center.select_kind(reviews.OUTSIDE)
    assert [item["kind"] for item in center.shown.values()] == [
        reviews.OUTSIDE
    ]

    app = center.winfo_toplevel()

    for size, details_row in (
        ("1250x700", 0), ("720x650", 0), ("720x1040", 1),
    ):
        app.geometry(size)
        app.update()
        assert center.detail_card.grid_info()["row"] == details_row
        # The save button is always inside the window.
        bottom = center.action.winfo_rooty() + center.action.winfo_height()
        assert center.action.winfo_ismapped()
        assert bottom <= app.winfo_rooty() + app.winfo_height()
