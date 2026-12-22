import os
import sys
import threading
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image

from src.core.application_service import process_import, DateReviewCancelled
from src.core.config_loader import get_municipalities
from src.core.resource_paths import resource_path
from src.processors.call_log_processor import load_call_log
from src.processors.active_alert_processor import load_active_alert
from src.processors.ops_report_processor import load_ops_report


ASSET_DIR = resource_path("assets")

OXFORD_WHITE = "#F7F8FA"
WHITE = "#FFFFFF"
GFAC_BLUE = "#17468F"
BLUE_HOVER = "#10366F"
GFAC_ORANGE = "#C25105"
ORANGE_HOVER = "#A94300"
NAVY_TEXT = "#172B4D"
SECONDARY_TEXT = "#52647D"
BORDER_COLOR = "#DCE3EC"
PALE_BLUE = "#EAF0F8"


class AmbulanceReconciliationApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("GFAC Ambulance Call Reconciliation")
        self.geometry("780x790")
        self.minsize(700, 730)
        self.configure(fg_color=OXFORD_WHITE)

        self.selected_files = {
            "call_log": tk.StringVar(value="No file selected"),
            "active_alert": tk.StringVar(value="No file selected"),
            "ops_report": tk.StringVar(value="No file selected"),
        }

        self.last_report_path = None
        self.logo_image = None

        self._set_application_icon()
        self._build_window()

    def _set_application_icon(self):
        icon_path = ASSET_DIR / "gfac_app.ico"

        if icon_path.exists():
            self.iconbitmap(str(icon_path))

    def _build_window(self):
        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")

        main = ctk.CTkFrame(
            self,
            fg_color=WHITE,
            corner_radius=18,
            border_width=1,
            border_color=BORDER_COLOR,
        )
        main.pack(fill="both", expand=True, padx=24, pady=24)

        logo_path = ASSET_DIR / "gfac_logo.png"

        if logo_path.exists():
            logo = Image.open(logo_path)
            self.logo_image = ctk.CTkImage(
                light_image=logo,
                dark_image=logo,
                size=(155, 155),
            )

            ctk.CTkLabel(
                main,
                text="",
                image=self.logo_image,
            ).pack(pady=(20, 4))

        ctk.CTkLabel(
            main,
            text="Ambulance Call Reconciliation",
            text_color=GFAC_BLUE,
            font=ctk.CTkFont(size=25, weight="bold"),
        ).pack(pady=(5, 5))

        ctk.CTkFrame(
            main,
            fg_color=GFAC_ORANGE,
            height=4,
            corner_radius=2,
            width=110,
        ).pack(pady=(5, 12))

        ctk.CTkLabel(
            main,
            text="Select the three source files to reconcile and generate your report.",
            text_color=SECONDARY_TEXT,
            font=ctk.CTkFont(size=13),
        ).pack(pady=(0, 20))

        self._add_file_selector(
            main,
            "01  |  Call Log Excel File",
            "call_log",
            [("Excel files", "*.xlsx *.xls"), ("All files", "*.*")],
        )

        self._add_file_selector(
            main,
            "02  |  Active Alert Excel File",
            "active_alert",
            [("Excel files", "*.xlsx *.xls"), ("All files", "*.*")],
        )

        self._add_file_selector(
            main,
            "03  |  Ops Report CSV File",
            "ops_report",
            [("CSV files", "*.csv"), ("All files", "*.*")],
        )

        self.status_label = ctk.CTkLabel(
            main,
            text="Waiting for files.",
            text_color=SECONDARY_TEXT,
            font=ctk.CTkFont(size=13),
            wraplength=650,
        )
        self.status_label.pack(pady=(22, 10))

        self.progress = ctk.CTkProgressBar(
            main,
            mode="indeterminate",
            progress_color=GFAC_ORANGE,
            fg_color=PALE_BLUE,
        )
        self.progress.pack(fill="x", padx=36, pady=8)
        self.progress.set(0)

        self.process_button = ctk.CTkButton(
            main,
            text="Process Files and Generate Report",
            height=46,
            corner_radius=9,
            fg_color=GFAC_BLUE,
            hover_color=BLUE_HOVER,
            text_color=WHITE,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self._start_processing,
        )
        self.process_button.pack(fill="x", padx=100, pady=(20, 10))

        self.open_report_button = ctk.CTkButton(
            main,
            text="Open Generated Report",
            height=40,
            corner_radius=9,
            fg_color=GFAC_ORANGE,
            hover_color=ORANGE_HOVER,
            text_color=WHITE,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._open_report,
            state="disabled",
        )
        self.open_report_button.pack(fill="x", padx=100, pady=(0, 22))

        ctk.CTkLabel(
            main,
            text="GOOD FELLOWSHIP AMBULANCE & EMS TRAINING INSTITUTE",
            text_color=SECONDARY_TEXT,
            font=ctk.CTkFont(size=10, weight="bold"),
        ).pack(pady=(0, 16))

    def _add_file_selector(self, parent, title, key, file_types):
        section = ctk.CTkFrame(
            parent,
            fg_color=OXFORD_WHITE,
            corner_radius=10,
            border_width=1,
            border_color=BORDER_COLOR,
        )
        section.pack(fill="x", padx=32, pady=7)

        ctk.CTkLabel(
            section,
            text=title,
            text_color=GFAC_BLUE,
            font=ctk.CTkFont(size=14, weight="bold"),
            anchor="w",
        ).pack(fill="x", padx=16, pady=(12, 5))

        row = ctk.CTkFrame(section, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(0, 12))

        ctk.CTkLabel(
            row,
            textvariable=self.selected_files[key],
            text_color=SECONDARY_TEXT,
            anchor="w",
            font=ctk.CTkFont(size=12),
            wraplength=460,
        ).pack(side="left", fill="x", expand=True, padx=(0, 12))

        ctk.CTkButton(
            row,
            text="Browse",
            width=105,
            height=34,
            corner_radius=7,
            fg_color=GFAC_BLUE,
            hover_color=BLUE_HOVER,
            text_color=WHITE,
            command=lambda: self._choose_file(key, file_types),
        ).pack(side="right")

    def _choose_file(self, key, file_types):
        path = filedialog.askopenfilename(filetypes=file_types)

        if path:
            self.selected_files[key].set(path)
            self.status_label.configure(
                text="File selection updated.",
                text_color=GFAC_BLUE,
            )

    def _start_processing(self):
        source_files = {
            key: value.get().strip()
            for key, value in self.selected_files.items()
        }

        missing = [
            key.replace("_", " ").title()
            for key, path in source_files.items()
            if not path or path == "No file selected"
        ]

        if missing:
            messagebox.showwarning(
                "Missing Files",
                "Please select all three files:\n\n" + "\n".join(missing),
            )
            return

        self.process_button.configure(state="disabled")
        self.open_report_button.configure(state="disabled")
        self.progress.start()
        self.status_label.configure(
            text="Processing files. This may take a few minutes...",
            text_color=GFAC_BLUE,
        )

        worker = threading.Thread(
            target=self._process_files,
            args=(source_files,),
            daemon=True,
        )
        worker.start()

    def _process_files(self, source_files):
        try:
            call_log = load_call_log(source_files["call_log"])
            active_alert = load_active_alert(source_files["active_alert"])
            ops_report = load_ops_report(source_files["ops_report"])

            report_folder = (
                Path.home()
                / "Documents"
                / "Ambulance Call Reconciliation Reports"
            )
            report_folder.mkdir(parents=True, exist_ok=True)

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_path = report_folder / f"Reconciliation_Report_{timestamp}.xlsx"

            result = process_import(
                call_log=call_log,
                active_alert=active_alert,
                ops_report=ops_report,
                source_files=source_files,
                output_path=output_path,
                date_review_callback=self._request_date_review,
                location_review_callback=self._request_location_review,
            )

            self.after(0, lambda: self._processing_succeeded(result))

        except DateReviewCancelled:
            self.after(0, self._processing_cancelled)

        except Exception as error:
            error_message = str(error)
            self.after(0, lambda: self._processing_failed(error_message))

    def _request_date_review(self, review_records):
        """
        Display date review on the Tkinter main thread.

        The import worker waits for the user's decision. The UI remains
        responsive because the dialog runs in the main event loop.
        """
        completed = threading.Event()
        decision = {"dates": None}

        def show_review():
            dialog = ctk.CTkToplevel(self)
            dialog.title("Dispatch Date Review")
            dialog.geometry("850x680")
            dialog.minsize(700, 500)
            dialog.transient(self)
            dialog.grab_set()

            container = ctk.CTkFrame(dialog, fg_color="transparent")
            container.pack(fill="both", expand=True, padx=22, pady=18)

            ctk.CTkLabel(
                container,
                text="Dispatch Date Review",
                font=ctk.CTkFont(size=23, weight="bold"),
                text_color=GFAC_BLUE,
            ).pack(anchor="w", pady=(0, 5))

            ctk.CTkLabel(
                container,
                text=(
                    f"{len(review_records)} date(s) need attention. "
                    "Enter a date only when you can confirm it. Records left "
                    "blank stay flagged and are excluded from official totals."
                ),
                wraplength=780,
                justify="left",
                text_color=NAVY_TEXT,
            ).pack(anchor="w", pady=(0, 14))

            scroll = ctk.CTkScrollableFrame(
                container,
                fg_color=OXFORD_WHITE,
                corner_radius=10,
            )
            scroll.pack(fill="both", expand=True)

            entries = {}

            for _, record in review_records.iterrows():
                row_number = int(record["Source Row"])
                original = str(record["Original Date"]) or "(blank)"
                ops_original = (
                    str(record.get("Original Ops Date", "") or "")
                    or "(none) " + str(record.get("Ops Match Detail", "") or "")
                )
                fnumber = str(record.get("Fnumber", "") or "") or "(missing)"
                address = str(record.get("Address", "") or "") or "(missing)"
                issue = str(record["Issue"])
                suggestion = str(record.get("AI Suggested Date", "") or "")
                explanation = str(record.get("AI Explanation", "") or "")

                card = ctk.CTkFrame(
                    scroll,
                    fg_color=WHITE,
                    corner_radius=9,
                    border_width=1,
                    border_color=BORDER_COLOR,
                )
                card.pack(fill="x", padx=7, pady=7)

                ctk.CTkLabel(
                    card,
                    text=f"Source row {row_number}  |  {issue}",
                    font=ctk.CTkFont(size=14, weight="bold"),
                    text_color=GFAC_BLUE,
                ).pack(anchor="w", padx=13, pady=(11, 3))

                ctk.CTkLabel(
                    card,
                    text=(
                        f"F26: {fnumber}  |  Address: {address}\n"
                        f"Active Alert received: {original}\n"
                        f"Ops Report date: {ops_original}"
                    ),
                    text_color=NAVY_TEXT,
                    wraplength=760,
                    justify="left",
                ).pack(anchor="w", padx=13, pady=3)

                if suggestion:
                    ctk.CTkLabel(
                        card,
                        text=f"AI suggestion, not confirmed: {suggestion}",
                        text_color=GFAC_BLUE,
                        wraplength=760,
                        justify="left",
                    ).pack(anchor="w", padx=13, pady=3)

                if explanation:
                    ctk.CTkLabel(
                        card,
                        text=f"AI explanation: {explanation}",
                        text_color=SECONDARY_TEXT,
                        wraplength=760,
                        justify="left",
                    ).pack(anchor="w", padx=13, pady=3)

                ctk.CTkLabel(
                    card,
                    text="Approved dispatch date (YYYY-MM-DD):",
                    text_color=NAVY_TEXT,
                ).pack(anchor="w", padx=13, pady=(8, 3))

                entry = ctk.CTkEntry(
                    card,
                    width=250,
                    placeholder_text="YYYY-MM-DD, or leave blank",
                )
                entry.pack(anchor="w", padx=13, pady=(0, 12))

                if suggestion:
                    def use_suggestion(target=entry, value=suggestion):
                        target.delete(0, "end")
                        target.insert(0, value)

                    ctk.CTkButton(
                        card,
                        text="Use AI suggestion",
                        width=150,
                        fg_color=GFAC_BLUE,
                        hover_color=BLUE_HOVER,
                        command=use_suggestion,
                    ).pack(anchor="w", padx=13, pady=(0, 12))

                entries[row_number] = entry

            def cancel_review():
                decision["dates"] = None
                dialog.grab_release()
                dialog.destroy()
                completed.set()

            def approve_review():
                approved = {}

                for row_number, entry in entries.items():
                    value = entry.get().strip()

                    if not value:
                        continue

                    try:
                        parsed = datetime.strptime(value, "%Y-%m-%d")
                        approved[row_number] = parsed.strftime("%Y-%m-%d")
                    except ValueError:
                        messagebox.showwarning(
                            "Date Needs Attention",
                            (
                                f"Source row {row_number} does not contain "
                                "a valid date in YYYY-MM-DD format."
                            ),
                            parent=dialog,
                        )
                        entry.focus_set()
                        return

                unresolved = len(entries) - len(approved)

                if unresolved and not messagebox.askyesno(
                    "Records Without a Date",
                    (
                        f"{unresolved} record(s) have no date. They will stay "
                        "flagged for review and be excluded from official "
                        "totals.\n\nContinue?"
                    ),
                    parent=dialog,
                ):
                    return

                decision["dates"] = approved
                dialog.grab_release()
                dialog.destroy()
                completed.set()

            buttons = ctk.CTkFrame(
                container,
                fg_color="transparent",
            )
            buttons.pack(fill="x", pady=(14, 0))

            ctk.CTkButton(
                buttons,
                text="Cancel Import",
                fg_color=OXFORD_WHITE,
                hover_color=BORDER_COLOR,
                text_color=NAVY_TEXT,
                command=cancel_review,
            ).pack(side="left")

            ctk.CTkButton(
                buttons,
                text="Save Review and Continue",
                fg_color=GFAC_BLUE,
                hover_color=BLUE_HOVER,
                command=approve_review,
            ).pack(side="right")

            dialog.protocol("WM_DELETE_WINDOW", cancel_review)
            dialog.focus_force()

        self.after(0, show_review)
        completed.wait()

        return decision["dates"]

    def _request_location_review(self, review_records):
        """Ask for the municipality of each call that could not be placed."""
        completed = threading.Event()
        decision = {"municipalities": None}
        leave = "Leave for review"

        def show_review():
            dialog = ctk.CTkToplevel(self)
            dialog.title("Location Review")
            dialog.geometry("850x680")
            dialog.minsize(700, 500)
            dialog.transient(self)
            dialog.grab_set()

            container = ctk.CTkFrame(dialog, fg_color="transparent")
            container.pack(fill="both", expand=True, padx=22, pady=18)

            ctk.CTkLabel(
                container,
                text="Location Review",
                font=ctk.CTkFont(size=23, weight="bold"),
                text_color=GFAC_BLUE,
            ).pack(anchor="w", pady=(0, 5))

            ctk.CTkLabel(
                container,
                text=(
                    f"{len(review_records)} call(s) need a municipality. "
                    "Choose one only when you can confirm it. The rest stay "
                    "flagged and are excluded from official totals."
                ),
                wraplength=780,
                justify="left",
                text_color=NAVY_TEXT,
            ).pack(anchor="w", pady=(0, 14))

            scroll = ctk.CTkScrollableFrame(
                container, fg_color=OXFORD_WHITE, corner_radius=10,
            )
            scroll.pack(fill="both", expand=True)

            choices = {}

            for _, record in review_records.iterrows():
                row_number = int(record["Source Row"])
                card = ctk.CTkFrame(
                    scroll,
                    fg_color=WHITE,
                    corner_radius=9,
                    border_width=1,
                    border_color=BORDER_COLOR,
                )
                card.pack(fill="x", padx=7, pady=7)

                ctk.CTkLabel(
                    card,
                    text=f"Source row {row_number}  |  {record['Issue']}",
                    font=ctk.CTkFont(size=14, weight="bold"),
                    text_color=GFAC_BLUE,
                ).pack(anchor="w", padx=13, pady=(11, 3))

                details = [
                    f"F26: {record['Fnumber'] or '(missing)'}",
                    f"Address: {record['Address'] or '(missing)'}"
                    f"  |  City: {record['City'] or '(missing)'}",
                    f"Coordinates: {record['Coordinate Verification']}"
                    f"  |  Address check: {record['Address Verification']}",
                ]

                if record["Coordinate Municipality"]:
                    details.append(
                        "Coordinates fall in: "
                        f"{record['Coordinate Municipality']}"
                    )

                ctk.CTkLabel(
                    card,
                    text="\n".join(details),
                    text_color=NAVY_TEXT,
                    wraplength=760,
                    justify="left",
                ).pack(anchor="w", padx=13, pady=3)

                choice = tk.StringVar(value=leave)
                choices[row_number] = choice

                if record["AI Suggested Address"]:
                    ctk.CTkLabel(
                        card,
                        text=(
                            "AI suggestion, not confirmed: "
                            f"{record['AI Suggested Address']}\n"
                            f"AI explanation: {record['AI Explanation']}"
                        ),
                        text_color=GFAC_BLUE,
                        wraplength=760,
                        justify="left",
                    ).pack(anchor="w", padx=13, pady=3)

                suggestion = record["AI Suggested Municipality"]

                if suggestion:
                    ctk.CTkButton(
                        card,
                        text=f"Use AI suggestion: {suggestion}",
                        fg_color=GFAC_BLUE,
                        hover_color=BLUE_HOVER,
                        command=lambda c=choice, s=suggestion: c.set(s),
                    ).pack(anchor="w", padx=13, pady=(3, 6))

                ctk.CTkOptionMenu(
                    card,
                    variable=choice,
                    values=[leave, *sorted(get_municipalities())],
                    width=250,
                    fg_color=GFAC_BLUE,
                    button_color=BLUE_HOVER,
                ).pack(anchor="w", padx=13, pady=(3, 12))

            def finish(municipalities):
                decision["municipalities"] = municipalities
                dialog.grab_release()
                dialog.destroy()
                completed.set()

            buttons = ctk.CTkFrame(container, fg_color="transparent")
            buttons.pack(fill="x", pady=(14, 0))

            ctk.CTkButton(
                buttons,
                text="Cancel Import",
                fg_color=OXFORD_WHITE,
                hover_color=BORDER_COLOR,
                text_color=NAVY_TEXT,
                command=lambda: finish(None),
            ).pack(side="left")

            ctk.CTkButton(
                buttons,
                text="Save Review and Continue",
                fg_color=GFAC_BLUE,
                hover_color=BLUE_HOVER,
                command=lambda: finish({
                    row_number: choice.get()
                    for row_number, choice in choices.items()
                    if choice.get() != leave
                }),
            ).pack(side="right")

            dialog.protocol("WM_DELETE_WINDOW", lambda: finish(None))
            dialog.focus_force()

        self.after(0, show_review)
        completed.wait()

        return decision["municipalities"]

    def _processing_cancelled(self):
        self.progress.stop()
        self.progress.set(0)
        self.process_button.configure(state="normal")
        self.status_label.configure(
            text="Import cancelled. No report or history was created.",
            text_color=GFAC_ORANGE,
        )

    def _processing_succeeded(self, result):

        self.progress.stop()
        self.progress.set(0)
        self.process_button.configure(state="normal")

        self.last_report_path = Path(result["report_path"])
        self.open_report_button.configure(state="normal")

        self.status_label.configure(
            text=f"Report generated successfully:\n{self.last_report_path}",
            text_color=GFAC_BLUE,
        )

        messagebox.showinfo(
            "Processing Complete",
            "Your reconciliation report was generated successfully.\n\n"
            + (
                f"{result['replaced_count']} call(s) from earlier imports "
                "were replaced by this import.\n\n"
                if result["replaced_count"] else ""
            ) +
            f"Report:\n{self.last_report_path}",
        )

    def _processing_failed(self, error):
        self.progress.stop()
        self.progress.set(0)
        self.process_button.configure(state="normal")
        self.status_label.configure(
            text="Processing failed. See error details.",
            text_color=GFAC_ORANGE,
        )

        messagebox.showerror("Processing Error", error)

    def _open_report(self):
        if self.last_report_path and self.last_report_path.exists():
            os.startfile(self.last_report_path)
        else:
            messagebox.showwarning(
                "Report Not Found",
                "The generated report could not be found.",
            )


def launch_app():
    app = AmbulanceReconciliationApp()
    app.mainloop()

