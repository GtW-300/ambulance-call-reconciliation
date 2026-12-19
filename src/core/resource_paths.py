import sys
from pathlib import Path


def resource_root() -> Path:
    """Return the bundled resource directory or development project root."""
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parents[2]


def resource_path(*parts: str) -> Path:
    """Resolve a read-only application resource."""
    return resource_root().joinpath(*parts)
