"""Modelos del dominio Interfaces (menús 3D, HUDs, pantallas Splash)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class InterfacePackage:
    name: str
    kind: str  # "menu_3d" | "hud" | "splash" | "tutorial"
    path: Path
    texture_count: int
    screen_count: int
    total_files: int
