"""Limits of the server."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    max_upload_bytes: int = 3_000_000
    max_seconds: float = 15
    max_words: int = 30
    max_characters: int = 500
