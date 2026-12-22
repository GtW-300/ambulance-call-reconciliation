import os
import sys
import threading
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image

from src.core.application_service import create_updated_report, process_import
from src.core.resource_paths import resource_path
from src.core.reviews import find_kinds
from src.processors.call_log_processor import load_call_log
from src.processors.active_alert_processor import load_active_alert
from src.processors.ops_report_processor import load_ops_report
from src.ui.review_center import ReviewCenter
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


ASSET_DIR = resource_path("assets")
IMPORT_PAGE, REVIEW_PAGE = "Import files", "Review Center"



class AmbulanceReconciliationApp(ctk.CTk):
    def __init__(self, database_path=None):
        super().__init__()

        self.title("GFAC Ambulance Call Reconciliation")
        self.geometry("1180x780")
        self.minsize(700, 620)
        self.configure(fg_color=OXFORD_WHITE)

        self.database_path = database_path
        self.selected_files = {
            key: tk.StringVar(value="No file selected")
            for key in ("call_log", "active_alert", "ops_report")
        }
        self.last_report_path = None
        self.logo_image = None

        self._set_application_icon()
        self._build_window()
        self.review_center.reload()

    def _set_application_icon(self):
        icon_path = ASSET_DIR / "gfac_app.ico"

        if icon_path.exists():
            self.iconbitmap(str(icon_path))

    def _build_window(self):
        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        header = ctk.CTkFrame(self, fg_color=WHITE, corner_radius=0)
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(1, weight=1)
        logo_path = ASSET_DIR / "gfac_logo.png"

        if logo_path.exists():
            logo = Image.open(logo_path)
            self.logo_image = ctk.CTkImage(
                light_image=logo, dark_image=logo, size=(58, 58),
            )
            ctk.CTkLabel(header, text="", image=self.logo_image).grid(
                row=0, column=0, padx=(20, 12), pady=8
            )

        ctk.CTkLabel(
            header,
            text="Ambulance Call Reconciliation",
            text_color=GFAC_BLUE,
            anchor="w",
            font=ctk.CTkFont(size=20, weight="bold"),
        ).grid(row=0, column=1, sticky="ew")

        self.tabs = {}

        for column, name in enumerate((IMPORT_PAGE, REVIEW_PAGE), start=2):
            tab = ctk.CTkButton(
                header, text=name, height=36, width=120, corner_radius=8,
                font=ctk.CTkFont(size=13, weight="bold"),
                command=lambda name=name: self.show_page(name),
            )
            tab.grid(row=0, column=column, padx=(0, 8 if column == 2 else 20))
            self.tabs[name] = tab

        ctk.CTkFrame(
            self, fg_color=GFAC_ORANGE, height=3, corner_radius=0,
        ).grid(row=1, column=0, sticky="ew")

        # Scrolls when the window is short, so every button stays reachable.
        main = ctk.CTkScrollableFrame(self, fg_color=OXFORD_WHITE)
        self.review_center = ReviewCenter(
            self, self.database_path, self._show_remaining,
            self._start_updated_report,
        )
        self.pages = {IMPORT_PAGE: main, REVIEW_PAGE: self.review_center}
        self._build_import_page(main)
        self.show_page(IMPORT_PAGE)

    def show_page(self, name):
        for page_name, page in self.pages.items():
            active = page_name == name

            if active:
                page.grid(row=2, column=0, sticky="nsew", padx=20, pady=16)
            else:
                page.grid_remove()

            self.tabs[page_name].configure(
                fg_color=GFAC_BLUE if active else PALE_BLUE,
                hover_color=BLUE_HOVER if active else BORDER_COLOR,
                text_color=WHITE if active else GFAC_BLUE,
            )

    def _show_remaining(self, remaining):
        self.tabs[REVIEW_PAGE].configure(
            text=f"{REVIEW_PAGE} ({remaining})" if remaining else REVIEW_PAGE
        )

    def _build_import_page(self, main):
        ctk.CTkLabel(
            main,
            text="Import source files",
            text_color=GFAC_BLUE,
            font=ctk.CTkFont(size=22, weight="bold"),
        ).pack(pady=(8, 2))

        ctk.CTkLabel(
            main,
            text="Select the three files to reconcile and generate your report.",
            text_color=SECONDARY_TEXT,
            font=ctk.CTkFont(size=13),
        ).pack(pady=(0, 12))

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
        self.open_report_button.pack(fill="x", padx=100, pady=(0, 10))

        self.review_button = ctk.CTkButton(
            main,
            text="Go to Review Center",
            height=40,
            corner_radius=9,
            fg_color=PALE_BLUE,
            hover_color=BORDER_COLOR,
            text_color=GFAC_BLUE,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=lambda: self.show_page(REVIEW_PAGE),
        )
        self.review_button.pack(fill="x", padx=100, pady=(0, 22))

        ctk.CTkLabel(
            main,
            text="GOOD FELLOWSHIP AMBULANCE & EMS TRAINING INSTITUTE",
            text_color=SECONDARY_TEXT,
            font=ctk.CTkFont(size=10, weight="bold"),
        ).pack(pady=(0, 16))

    def _add_file_selector(self, parent, title, key, file_types):
        section = ctk.CTkFrame(
            parent,
            fg_color=WHITE,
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

    @staticmethod
    def _new_report_path():
        folder = (
            Path.home() / "Documents" / "Ambulance Call Reconciliation Reports"
        )
        folder.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        return folder / f"Reconciliation_Report_{timestamp}.xlsx"

    def _start_updated_report(self):
        """Write a new report that includes every saved review."""
        button = self.review_center.report_button
        button.configure(state="disabled", text="Creating report...")

        def finish(report_path=None, error=None):
            button.configure(state="normal", text="Create updated report")

            if error:
                messagebox.showerror("Report Not Created", error)
                return

            self.last_report_path = report_path
            self.open_report_button.configure(state="normal")

            if messagebox.askyesno(
                "Report Created", f"Saved as {report_path.name}.\n\nOpen it?"
            ):
                self._open_report()

        def work():
            try:
                path = create_updated_report(
                    self._new_report_path(), self.database_path
                )["report_path"]
                self.after(0, lambda: finish(report_path=Path(path)))
            except Exception as error:
                message = str(error)
                self.after(0, lambda: finish(error=message))

        threading.Thread(target=work, daemon=True).start()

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
        self.progress.configure(mode="indeterminate")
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

            output_path = self._new_report_path()

            result = process_import(
                call_log=call_log,
                active_alert=active_alert,
                ops_report=ops_report,
                source_files=source_files,
                output_path=output_path,
                database_path=self.database_path,
                # Nothing is decided during the import. Open items are saved
                # and wait in the Review Center.
                date_review_callback=lambda records: {},
                location_review_callback=lambda records: {},
            )

            self.after(0, lambda: self._processing_succeeded(result))

        except Exception as error:
            error_message = str(error)
            self.after(0, lambda: self._processing_failed(error_message))

    def _processing_succeeded(self, result):
        self.progress.stop()
        self.progress.configure(mode="determinate")
        self.progress.set(0)
        self.process_button.configure(state="normal")

        self.last_report_path = Path(result["report_path"])
        self.open_report_button.configure(state="normal")

        self.status_label.configure(
            text=f"Report generated successfully:\n{self.last_report_path}",
            text_color=GFAC_BLUE,
        )

        self.review_center.reload()
        new_calls = result["reconciled_calls"]
        waiting = sum(
            len(find_kinds(record)) for record in new_calls.to_dict("records")
        )

        messagebox.showinfo(
            "Processing Complete",
            "Your reconciliation report was generated successfully.\n\n"
            + (
                f"{waiting} item(s) from this import are waiting in the "
                "Review Center.\n\n" if waiting else ""
            )
            + (
                f"{result['replaced_count']} call(s) from earlier imports "
                "were replaced by this import.\n\n"
                if result["replaced_count"] else ""
            ) +
            f"Report:\n{self.last_report_path}",
        )

    def _processing_failed(self, error):
        self.progress.stop()
        self.progress.configure(mode="determinate")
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

