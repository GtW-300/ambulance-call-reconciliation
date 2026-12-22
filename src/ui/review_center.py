"""The Review Center: everything that needs a person, and the progress."""

import tkinter as tk
from tkinter import ttk

import customtkinter as ctk

from src.core import reviews
from src.core.config_loader import get_municipalities
from src.core.source_dates import is_blank
from src.ui.theme import (
    BLUE_HOVER,
    BORDER_COLOR,
    GFAC_BLUE,
    GFAC_ORANGE,
    NAVY_TEXT,
    ORANGE_HOVER,
    OXFORD_WHITE,
    PALE_BLUE,
    SECONDARY_TEXT,
    WHITE,
)

ALL = "All reviews"
OPEN, DONE, EITHER = "Needs review", "Reviewed", "Both"
ALL_MONTHS = "All months"
CHOOSE = "Choose a municipality"

# Below WIDE the tiles wrap. The details then move under the list if the
# window is tall enough, otherwise the list keeps only its main columns.
WIDE = 900
TALL = 800

COLUMNS = {
    "status": ("Status", 100),
    "kind": ("Review type", 150),
    "date": ("Date", 90),
    "fnumber": ("F26", 100),
    "address": ("Address", 190),
}


def text_of(value, default="(none)") -> str:
    return default if is_blank(value) else str(value)


def wrap_to_width(label) -> None:
    """Keep a label's text wrapped to the space it has."""
    def update(event):
        width = max(int(event.width / label._get_widget_scaling()) - 8, 100)

        if width != label.cget("wraplength"):
            label.configure(wraplength=width)

    # CTkLabel.bind listens to two inner widgets of different widths, which
    # would change the wrapping back and forth forever.
    tk.Misc.bind(label, "<Configure>", update, "+")


class ReviewCenter(ctk.CTkFrame):
    """Shows the tally, a filterable list, and one call at a time."""

    def __init__(self, parent, database_path=None, on_change=None,
                 on_report=None):
        super().__init__(parent, fg_color="transparent")
        self.database_path = database_path
        self.on_change = on_change or (lambda remaining: None)
        self.items = []
        self.shown = {}
        self.kind = ALL
        self.tiles = {}
        self.choice = None
        self.displayed = None
        self._layout = None

        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        self._build_tally(on_report)
        self._build_filters()
        self._build_body()
        self.bind("<Configure>", self._arrange)

    # Building

    def _build_tally(self, on_report):
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(0, weight=1)

        self.headline = ctk.CTkLabel(
            top, text="", anchor="w", text_color=GFAC_BLUE,
            font=ctk.CTkFont(size=22, weight="bold"),
        )
        self.headline.grid(row=0, column=0, sticky="ew")
        self.subline = ctk.CTkLabel(
            top, text="", anchor="w", text_color=SECONDARY_TEXT,
        )
        self.subline.grid(row=1, column=0, sticky="ew")

        self.report_button = ctk.CTkButton(
            top, text="Create updated report", height=36, width=180,
            fg_color=GFAC_ORANGE, hover_color=ORANGE_HOVER, text_color=WHITE,
            font=ctk.CTkFont(size=13, weight="bold"), command=on_report,
        )
        self.report_button.grid(row=0, column=1, rowspan=2, padx=(12, 0))

        self.bar = ctk.CTkProgressBar(
            top, height=10, progress_color=GFAC_ORANGE, fg_color=PALE_BLUE,
        )
        self.bar.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(8, 10))

        self.tile_area = ctk.CTkFrame(top, fg_color="transparent")
        self.tile_area.grid(row=3, column=0, columnspan=2, sticky="ew")

        for name in (ALL, *reviews.KINDS):
            tile = ctk.CTkFrame(
                self.tile_area, fg_color=WHITE, corner_radius=10,
                border_width=2, border_color=BORDER_COLOR, cursor="hand2",
            )
            count = ctk.CTkLabel(
                tile, text="0", height=28, text_color=NAVY_TEXT,
                font=ctk.CTkFont(size=22, weight="bold"),
            )
            count.pack(anchor="w", padx=12, pady=(8, 0))
            title = ctk.CTkLabel(
                tile, text=name, height=18, text_color=NAVY_TEXT,
                font=ctk.CTkFont(size=12, weight="bold"),
            )
            title.pack(anchor="w", padx=12)
            detail = ctk.CTkLabel(
                tile, text="", height=18, text_color=SECONDARY_TEXT,
                font=ctk.CTkFont(size=11),
            )
            detail.pack(anchor="w", padx=12, pady=(0, 8))

            for widget in (tile, count, title, detail):
                widget.bind(
                    "<Button-1>", lambda _, name=name: self.select_kind(name)
                )

            self.tiles[name] = (tile, count, detail)

    def _build_filters(self):
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.grid(row=1, column=0, sticky="ew", pady=10)

        self.status = ctk.CTkSegmentedButton(
            row, values=[OPEN, DONE, EITHER], fg_color=PALE_BLUE,
            selected_color=GFAC_BLUE, selected_hover_color=BLUE_HOVER,
            unselected_color=PALE_BLUE, unselected_hover_color=BORDER_COLOR,
            text_color=NAVY_TEXT, command=self._select_status,
        )
        self.status.pack(side="left")
        self._select_status(OPEN, refresh=False)

        self.month = ctk.CTkOptionMenu(
            row, values=[ALL_MONTHS], width=130, fg_color=GFAC_BLUE,
            button_color=BLUE_HOVER, command=lambda _: self.show_list(),
        )
        self.month.pack(side="left", padx=10)

        self.reviewer = ctk.CTkEntry(
            row, width=170, placeholder_text="Your name",
        )
        self.reviewer.pack(side="right")
        ctk.CTkLabel(row, text="Reviewer", text_color=NAVY_TEXT).pack(
            side="right", padx=8
        )

    def _build_body(self):
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.grid(row=2, column=0, sticky="nsew")

        self.list_card = ctk.CTkFrame(
            self.body, fg_color=WHITE, corner_radius=10, border_width=1,
            border_color=BORDER_COLOR,
        )
        self.list_card.rowconfigure(0, weight=1)
        self.list_card.columnconfigure(0, weight=1)

        self.table = ttk.Treeview(
            self.list_card, columns=list(COLUMNS), show="headings",
            selectmode="browse", style="Review.Treeview", height=4,
        )
        scrollbar = ctk.CTkScrollbar(self.list_card, command=self.table.yview)
        self.table.configure(yscrollcommand=scrollbar.set)
        self.table.grid(row=0, column=0, sticky="nsew", padx=(8, 0), pady=8)
        scrollbar.grid(row=0, column=1, sticky="ns", padx=4, pady=8)
        self.table.tag_configure("done", foreground=SECONDARY_TEXT)
        self.table.bind("<<TreeviewSelect>>", self._selection_changed)

        self.detail_card = ctk.CTkFrame(
            self.body, fg_color=WHITE, corner_radius=10, border_width=1,
            border_color=BORDER_COLOR,
        )
        self.detail_card.rowconfigure(0, weight=1)
        self.detail_card.columnconfigure(0, weight=1)
        self.details = ctk.CTkScrollableFrame(
            self.detail_card, fg_color=WHITE, corner_radius=0, width=100,
            height=60,
        )
        self.details.grid(row=0, column=0, sticky="nsew", padx=4, pady=(6, 0))

        # The main button stays visible however long the details are.
        self.footer = ctk.CTkFrame(self.detail_card, fg_color="transparent")
        self.footer.grid(row=1, column=0, sticky="ew", padx=8, pady=(2, 8))
        self.message = ctk.CTkLabel(
            self.footer, text="", text_color=GFAC_ORANGE, height=18,
            anchor="w", justify="left",
        )
        self.message.pack(fill="x", padx=6)
        wrap_to_width(self.message)
        self.action = ctk.CTkButton(
            self.footer, text="", height=38, fg_color=GFAC_BLUE,
            hover_color=BLUE_HOVER, text_color=WHITE,
            font=ctk.CTkFont(size=13, weight="bold"),
        )

    def _style_table(self, scaling):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.layout("Review.Treeview", [
            ("Treeview.treearea", {"sticky": "nsew"}),
        ])
        style.configure(
            "Review.Treeview", background=WHITE, fieldbackground=WHITE,
            foreground=NAVY_TEXT, borderwidth=0, relief="flat",
            rowheight=round(30 * scaling),
            font=("Segoe UI", -round(13 * scaling)),
        )
        style.configure(
            "Review.Treeview.Heading", background=PALE_BLUE,
            foreground=GFAC_BLUE, relief="flat", padding=round(5 * scaling),
            font=("Segoe UI", -round(12 * scaling), "bold"),
        )
        style.map(
            "Review.Treeview", background=[("selected", GFAC_BLUE)],
            foreground=[("selected", WHITE)],
        )
        style.map("Review.Treeview.Heading", background=[])

        for name, (title, width) in COLUMNS.items():
            self.table.heading(name, text=title, anchor="w")
            self.table.column(
                name, width=round(width * scaling),
                minwidth=round(60 * scaling), stretch=name == "address",
            )

    # Responsive layout

    def _arrange(self, event):
        scaling = self._get_widget_scaling()
        width = event.width / scaling
        wide = width >= WIDE
        side_by_side = wide or event.height / scaling < TALL
        layout = (wide, side_by_side, scaling)

        if layout == self._layout or width < 50:
            return

        if self._layout is None or self._layout[2] != scaling:
            self._style_table(scaling)

        self._layout = layout
        columns = 6 if wide else 3

        for index in range(6):
            self.tile_area.columnconfigure(
                index, weight=1 if index < columns else 0,
                uniform="tiles" if index < columns else "",
            )

        for index, (tile, _, _) in enumerate(self.tiles.values()):
            tile.grid(
                row=index // columns, column=index % columns, sticky="nsew",
                padx=3, pady=3,
            )

        self.table.configure(displaycolumns=(
            ("kind", "fnumber") if side_by_side and not wide else "#all"
        ))
        self.table.column("kind", stretch=side_by_side and not wide)
        self.body.columnconfigure(0, weight=3, uniform="body")
        self.body.columnconfigure(
            1, weight=2 if side_by_side else 0,
            uniform="body" if side_by_side else "",
        )
        self.body.rowconfigure(0, weight=1, uniform="rows")
        self.body.rowconfigure(
            1, weight=0 if side_by_side else 1,
            uniform="" if side_by_side else "rows",
        )
        self.list_card.grid(row=0, column=0, sticky="nsew")
        self.detail_card.grid(
            row=0 if side_by_side else 1, column=1 if side_by_side else 0,
            sticky="nsew", padx=(10 if side_by_side else 0, 0),
            pady=(0 if side_by_side else 10, 0),
        )

    # Showing data

    def reload(self, keep_position=None, call_id=None):
        """
        Read saved items again, or only one call's when call_id is given.

        keep_position reselects near that row.
        """
        changed = reviews.load_items(self.database_path, call_id)

        if call_id is not None:
            changed += [
                item for item in self.items if item["call_id"] != call_id
            ]

        self.items = reviews.sort_items(changed)
        months = sorted({item["month"] for item in self.items})
        self.month.configure(values=[ALL_MONTHS, *months])

        if self.month.get() not in months:
            self.month.set(ALL_MONTHS)

        if not self.reviewer.get().strip():
            finished = [item for item in self.items if item["reviewed"]]

            if finished:
                latest = max(finished, key=lambda item: item["reviewed_at"])
                self.reviewer.insert(0, latest["reviewer"])

        self.show_list(keep_position)

    def select_kind(self, name):
        self.kind = ALL if name == self.kind else name
        self.show_list()

    def _select_status(self, value, refresh=True):
        self.status.set(value)

        # The selected part is dark blue, so its text must be white.
        for name, button in self.status._buttons_dict.items():
            button.configure(
                text_color=WHITE if name == value else NAVY_TEXT
            )

        if refresh:
            self.show_list()

    def show_list(self, keep_position=None):
        month = self.month.get()
        in_month = [
            item for item in self.items
            if month in (ALL_MONTHS, item["month"])
        ]
        self._show_tally(in_month)
        status = self.status.get()

        self.table.delete(*self.table.get_children())
        self.shown = {}

        for item in in_month:
            if self.kind not in (ALL, item["kind"]):
                continue
            if status != EITHER and item["reviewed"] != (status == DONE):
                continue

            record = item["record"]
            row = self.table.insert(
                "", "end", tags=("done",) if item["reviewed"] else (),
                values=(
                    "✓ Reviewed" if item["reviewed"] else "Needs review",
                    item["kind"],
                    text_of(record.get("Dispatch Date"), "No date"),
                    text_of(record.get("Fnumber"), "Missing"),
                    text_of(record.get("Active Alert Address"), "Missing"),
                ),
            )
            self.shown[row] = item

        rows = list(self.shown)

        if rows:
            row = rows[min(keep_position or 0, len(rows) - 1)]
            self.table.selection_set(row)
            self.table.focus(row)
            self.table.see(row)

        self.show_details()

    def _show_tally(self, items):
        table = reviews.tally(items).set_index("Review Type")
        total = table.loc["Total"]
        everything = reviews.tally(self.items).iloc[-1]
        self.on_change(int(everything["Remaining"]))

        if not self.items:
            self.headline.configure(text="Nothing to review")
            self.subline.configure(
                text="Import your files. Calls that need a person appear here."
            )
        else:
            blocked = int(
                table.loc[list(reviews.UNCOUNTED_KINDS), "Remaining"].sum()
            )
            self.headline.configure(
                text=f"{total['Reviewed']} of {total['Items']} reviewed"
            )
            self.subline.configure(
                text="All reviews are finished." if not total["Remaining"]
                else f"{total['Remaining']} left. {blocked} of them affect "
                "official totals."
            )

        self.bar.set(
            total["Reviewed"] / total["Items"] if total["Items"] else 0
        )
        self.report_button.configure(
            state="normal" if self.items else "disabled"
        )

        for name, (tile, count, detail) in self.tiles.items():
            row = total if name == ALL else table.loc[name]
            count.configure(
                text=str(row["Remaining"]),
                text_color=GFAC_ORANGE if row["Remaining"] else GFAC_BLUE,
            )
            detail.configure(
                text=f"left, {row['Reviewed']} of {row['Items']} done"
                if row["Items"] else "none found"
            )
            tile.configure(
                border_color=GFAC_BLUE if name == self.kind else BORDER_COLOR,
                fg_color=PALE_BLUE if name == self.kind else WHITE,
            )

    def _label(self, text, color=NAVY_TEXT, size=13, weight="normal", pady=2):
        label = ctk.CTkLabel(
            self.details, text=text, text_color=color, justify="left",
            anchor="w", font=ctk.CTkFont(size=size, weight=weight),
        )
        label.pack(fill="x", padx=10, pady=pady)
        wrap_to_width(label)
        return label

    def _set_action(self, text, command):
        self.action.configure(text=text, command=command)
        self.action.pack(fill="x", padx=6, pady=(2, 0))

    def _button(self, text, command):
        button = ctk.CTkButton(
            self.details, text=text, height=34, fg_color=PALE_BLUE,
            hover_color=BORDER_COLOR, text_color=GFAC_BLUE, command=command,
            font=ctk.CTkFont(size=13, weight="bold"),
        )
        button.pack(fill="x", padx=10, pady=5)

    def selected_item(self):
        selection = self.table.selection()
        return self.shown.get(selection[0]) if selection else None

    def _selection_changed(self, _event):
        # The table also reports selections that show_list already displayed.
        if self.selected_item() is not self.displayed:
            self.show_details()

    def show_details(self):
        for widget in self.details.winfo_children():
            widget.destroy()

        self.details._parent_canvas.yview_moveto(0)
        self.choice = None
        self.message.configure(text="")
        self.action.pack_forget()
        item = self.displayed = self.selected_item()

        if item is None:
            self._label(
                "Nothing here. Choose another tile or filter."
                if self.items else "No calls to show yet.",
                SECONDARY_TEXT, pady=12,
            )
            return

        record = item["record"]
        self._label(item["kind"], GFAC_BLUE, 17, "bold", pady=(8, 2))
        self._label(item["reason"])

        city = text_of(record.get("Active Alert City"), "")
        coordinates = ", ".join(
            text_of(record.get(f"Active Alert {name}"), "missing")
            for name in ("Latitude", "Longitude")
        )
        facts = [
            ("F26", text_of(record.get("Fnumber"), "Missing")),
            ("Address", ", ".join(filter(None, (
                text_of(record.get("Active Alert Address"), "Missing"), city,
            )))),
            ("Received", text_of(record.get("Original Active Alert Received"))),
            ("Date used", text_of(record.get("Dispatch Date"), "No date")),
            ("Municipality", text_of(record.get("Verified Municipality"))),
            ("Coordinates", coordinates),
            ("Workbook row", text_of(record.get("Source Row"))),
        ]
        card = ctk.CTkFrame(
            self.details, fg_color=OXFORD_WHITE, corner_radius=8,
        )
        card.pack(fill="x", padx=10, pady=8)
        card.columnconfigure(1, weight=1)

        for row, (name, value) in enumerate(facts):
            ctk.CTkLabel(
                card, text=name, text_color=SECONDARY_TEXT, height=22,
                font=ctk.CTkFont(size=12),
            ).grid(row=row, column=0, sticky="nw", padx=(10, 12), pady=1)
            label = ctk.CTkLabel(
                card, text=value, text_color=NAVY_TEXT, height=22,
                anchor="w", justify="left", font=ctk.CTkFont(size=13),
            )
            label.grid(row=row, column=1, sticky="ew", padx=(0, 8), pady=1)
            wrap_to_width(label)

        if item["reviewed"]:
            decision = item["value"] or "Checked"
            self._label(f"Decision: {decision}", weight="bold")
            self._label(
                f"{item['reviewer']}, {item['reviewed_at']}", SECONDARY_TEXT
            )
            self._set_action("Reopen this review", self.reopen)
        else:
            self._show_decision(item)

    def _show_decision(self, item):
        kind, record = item["kind"], item["record"]

        if kind == reviews.DATE:
            suggestion = text_of(record.get("AI Suggested Date"), "")
            self._label("Dispatch date (YYYY-MM-DD)", weight="bold")
            self.choice = ctk.CTkEntry(
                self.details, placeholder_text="YYYY-MM-DD", height=34,
            )
            self.choice.pack(fill="x", padx=10, pady=4)
            self.choice.bind("<Return>", lambda _: self.save())
            self._show_suggestion(suggestion, suggestion, "")
            self._set_action("Save date", self.save)

        elif kind in (reviews.LOCATION, reviews.LOCATION_CHECK):
            current = text_of(record.get("Verified Municipality"), "")
            self._label("Municipality", weight="bold")
            self.choice = ctk.CTkOptionMenu(
                self.details, values=sorted(get_municipalities()), height=34,
                fg_color=PALE_BLUE, button_color=BORDER_COLOR,
                button_hover_color=BORDER_COLOR, text_color=NAVY_TEXT,
            )
            self.choice.set(
                current if kind == reviews.LOCATION_CHECK else CHOOSE
            )
            self.choice.pack(fill="x", padx=10, pady=4)

            if kind == reviews.LOCATION:
                self._show_suggestion(
                    text_of(record.get("AI Suggested Address"), ""),
                    text_of(record.get("AI Suggested Municipality"), ""),
                    text_of(record.get("AI Explanation"), ""),
                )

                if current:
                    self._button(
                        f"Use coordinates: {current}",
                        lambda: self._fill(current),
                    )

            self._set_action("Save municipality", self.save)

        else:
            self._set_action("Mark as checked", self.save)

    def _show_suggestion(self, shown, value, explanation):
        if not shown:
            return

        self._label(
            f"AI suggestion, not confirmed: {shown}"
            + (f"\n{explanation}" if explanation else ""),
            GFAC_BLUE,
        )

        if value:
            self._button(
                f"Use AI suggestion: {value}", lambda: self._fill(value)
            )

    def _fill(self, value):
        if isinstance(self.choice, ctk.CTkEntry):
            self.choice.delete(0, "end")
            self.choice.insert(0, value)
        else:
            self.choice.set(value)

    # Decisions

    def save(self):
        item = self.selected_item()
        value = self.choice.get().strip() if self.choice else None
        self._change(lambda: reviews.save_review(
            item["call_id"], item["kind"], None if value == CHOOSE else value,
            self.reviewer.get(), self.database_path,
        ))

    def reopen(self):
        item = self.selected_item()
        self._change(lambda: reviews.reopen_review(
            item["call_id"], item["kind"], self.database_path
        ))

    def _change(self, action):
        item = self.selected_item()

        if item is None:
            return

        position = self.table.index(self.table.selection()[0])

        try:
            action()
        except Exception as error:
            self.message.configure(text=str(error))

            if not self.reviewer.get().strip():
                self.reviewer.focus_set()
            return

        # In a filtered list the next open item moves into this position.
        self.reload(keep_position=position, call_id=item["call_id"])
