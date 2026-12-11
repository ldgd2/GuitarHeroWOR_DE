"""Modelos de texturas `.img` de FreeStyleGames."""
from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum


class ImgPixelFormat(IntEnum):
    DXT1 = 5
    DXT5 = 9


@dataclass(frozen=True)
class ImgHeader:
    width: int
    height: int
    depth: int
    pitch: int
    format_id: int
    flags: int
    extra: int

    @property
    def format_name(self) -> str:
        if self.format_id == ImgPixelFormat.DXT1:
            return "DXT1"
        if self.format_id == ImgPixelFormat.DXT5:
            return "DXT5"
        return f"UNKNOWN_{self.format_id}"
