import tkinter as tk
from tkinter import messagebox

from src.core.ollama_runtime import start_bundled_ollama

def main():
    try:
        start_bundled_ollama()
    except Exception as error:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(
            "Local AI Startup Failed",
            "The bundled offline AI service could not start.\n\n" + str(error)
        )
        root.destroy()
        return

    from src.ui.main_window import launch_app
    launch_app()

if __name__ == "__main__":
    main()
