"""Limits of the server."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    # Part of the contract with the app.
    max_upload_bytes: int = 3_000_000
    max_seconds: float = 15
    max_words: int = 30
    max_characters: int = 500
    # May differ per server.
    waiting: int = 2
    per_minute: int = 10
    per_day: int = 100
    total_per_day: int = 500

    @classmethod
    def from_environment(cls) -> "Settings":
        """`VOISHY_PER_DAY=50` changes `per_day`, and so on for the last four."""
        names = ("waiting", "per_minute", "per_day", "total_per_day")
        found = {name: os.environ.get(f"VOISHY_{name.upper()}") for name in names}
        return cls(**{name: int(value) for name, value in found.items() if value})
