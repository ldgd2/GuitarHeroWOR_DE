"""Contratos y modelos base compartidos entre capas."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class GameSource:
    """Describe una instalación o volcado de DJ Hero 1 o DJ Hero 2."""

    root: Path
    title: str
    has_common_xml: bool
    has_far_dir: bool
    disc_parts: tuple[Path, ...] = field(default_factory=tuple)

    @property
    def is_dj_hero_2_disc(self) -> bool:
        return len(self.disc_parts) > 0


@dataclass(frozen=True)
class ArchiveEntry:
    """Entrada genérica dentro de un contenedor binario."""

    path: str
    size: int
    compressed_size: int
    offset: int
    compressed: bool
