"""Modelos del contenedor FSAR (.FAR)."""
from __future__ import annotations

from dataclasses import dataclass

from gh_suite.containers.freestyle.shared.contracts.models import ArchiveEntry


@dataclass(frozen=True)
class FsarHeader:
    magic: str
    version: int
    data_offset: int
    entry_count: int


@dataclass(frozen=True)
class FsarEntry(ArchiveEntry):
    flags: int = 0
