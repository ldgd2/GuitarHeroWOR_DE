"""Modelos del contenedor FSG-FILE-SYSTEM (`DISC0.IMG.part*` de DJ Hero 2)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FsgHeader:
    magic: str
    version: int
    toc_end_offset: int
    total_blocks_hint: int
    record_table_end: int
    root_dir_offset: int
    hash_entry_count: int


@dataclass(frozen=True)
class FsgTocItem:
    hash_value: int
    flag: int  # 1 = directorio, 2 = archivo
    record_offset: int
    block_offset: int
    size: int

    @property
    def byte_offset(self) -> int:
        return self.block_offset * 1024


@dataclass(frozen=True)
class FsgDirectoryListing:
    record_offset: int
    byte_offset: int
    subdirs: tuple[str, ...]
    files: tuple[str, ...]
