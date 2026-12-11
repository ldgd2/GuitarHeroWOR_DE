"""Modelos del dominio Skins (decks, skins de tornamesa y personajes)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DeckSkinPackage:
    name: str
    far_path: Path
    kind: str  # "deck" | "deck_skin" | "costume"
    texture_count: int
    total_files: int
