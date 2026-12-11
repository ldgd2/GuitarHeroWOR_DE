"""Modelos del dominio Venues (escenarios de DJ Hero)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class VenuePackage:
    code_id: str
    id_tag: str
    entity_path: str
    ingame: bool
    ondisc: bool
    far_path: Path | None = None
