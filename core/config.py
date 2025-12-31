
"""Application configuration handling."""
from dataclasses import dataclass


@dataclass
class AppConfig:
    """Runtime configuration for the app."""

    # Global hotkey that triggers capture/overlay flow.
    hotkey: str = "ctrl+shift+o"

    # Target executable name to capture (e.g. 'notepad.exe').
    target_exe: str = "notepad.exe"

    # Window title substring to narrow down selection (optional).
    window_title_hint: str | None = None
