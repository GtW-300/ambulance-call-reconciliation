import sys
from pathlib import Path

def resource_root():
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parents[2]

def resource_path(*parts):
    return resource_root().joinpath(*parts)
