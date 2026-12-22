import tkinter as tk
from tkinter import messagebox

from src.core.ollama_runtime import find_ai_problem

def main():
    # AI only offers suggestions, so reconciliation works without it.
    problem = find_ai_problem()

    if problem:
        root = tk.Tk()
        root.withdraw()
        messagebox.showwarning(
            "Local AI Unavailable",
            "AI suggestions are off. Reconciliation and reports still work."
            "\n\n" + problem
        )
        root.destroy()

    from src.ui.main_window import launch_app
    launch_app()

if __name__ == "__main__":
    main()
