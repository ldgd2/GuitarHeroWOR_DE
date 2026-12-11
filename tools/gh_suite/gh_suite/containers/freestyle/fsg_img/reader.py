"""Lector del sistema de archivos `FSG-FILE-SYSTEM` (DJ Hero 2)."""
from __future__ import annotations

from pathlib import Path
import struct

from gh_suite.containers.freestyle.fsg_img.models import FsgDirectoryListing, FsgHeader, FsgTocItem
from gh_suite.containers.freestyle.shared.binary.stream import MultiPartReader, unpack_be
from gh_suite.containers.freestyle.shared.errors.exceptions import DjHeroFormatError

FSG_MAGIC = b"FSG-FILE-SYSTEM\x00"
HASH_TABLE_START = 0x38


class FsgImageReader:
    """Lee tablas TOC y directorios desde `DISC0.IMG.part0`, `.part1`, ..."""

    def __init__(self, parts: list[Path] | tuple[Path, ...]) -> None:
        self.volume = MultiPartReader(parts)
        self.header = self._parse_header()
        self.items = self._parse_toc()

    @classmethod
    def from_disc_dir(cls, x360_or_root: str | Path) -> "FsgImageReader":
        base = Path(x360_or_root)
        x360 = base / "X360" if (base / "X360").is_dir() else base
        parts = sorted(x360.glob("DISC0.IMG.part*"))
        if not parts:
            raise DjHeroFormatError(f"No se encontraron archivos DISC0.IMG.part* en {x360}")
        return cls(parts)

    def _parse_header(self) -> FsgHeader:
        raw = self.volume.read_at(0, 0x40)
        magic, version, toc_end, blk_hint, rec_end = unpack_be(">16sIIII", raw, 0)
        if magic != FSG_MAGIC:
            raise DjHeroFormatError(f"Firma FSG inválida: {magic!r}")
        root_dir_off, _u1, _u2, hash_count = unpack_be(">IIII", raw, 0x20)
        return FsgHeader(
            magic=magic.rstrip(b"\x00").decode("ascii"),
            version=version,
            toc_end_offset=toc_end,
            total_blocks_hint=blk_hint,
            record_table_end=rec_end,
            root_dir_offset=root_dir_off,
            hash_entry_count=hash_count,
        )

    def _parse_toc(self) -> list[FsgTocItem]:
        hash_bytes_len = self.header.hash_entry_count * 8
        rec_start = HASH_TABLE_START + hash_bytes_len
        toc_buf = self.volume.read_at(0, self.header.record_table_end + 8)

        items: list[FsgTocItem] = []
        for idx in range(self.header.hash_entry_count):
            h_val, ptr = struct.unpack_from(">II", toc_buf, HASH_TABLE_START + idx * 8)
            flag = ptr >> 24
            rec_off = ptr & 0xFFFFFF
            if rec_off < rec_start or rec_off + 8 > len(toc_buf):
                continue
            blk_off, size = struct.unpack_from(">II", toc_buf, rec_off)
            items.append(
                FsgTocItem(
                    hash_value=h_val,
                    flag=flag,
                    record_offset=rec_off,
                    block_offset=blk_off,
                    size=size,
                )
            )
        return items

    def read_item_bytes(self, item: FsgTocItem) -> bytes:
        return self.volume.read_at(item.byte_offset, item.size)

    def parse_directory_item(self, item: FsgTocItem) -> FsgDirectoryListing:
        raw = self.read_item_bytes(item)
        subdirs: list[str] = []
        files: list[str] = []
        for token in raw.split(b"\x00"):
            if not token:
                continue
            tag = chr(token[0])
            name = token[1:].decode("utf-8", errors="replace")
            if tag == "D":
                subdirs.append(name)
            elif tag == "F":
                files.append(name)
        return FsgDirectoryListing(
            record_offset=item.record_offset,
            byte_offset=item.byte_offset,
            subdirs=tuple(subdirs),
            files=tuple(files),
        )

    def list_directories(self) -> list[FsgDirectoryListing]:
        return [self.parse_directory_item(it) for it in self.items if it.flag == 1]

    def list_files(self) -> list[FsgTocItem]:
        return [it for it in self.items if it.flag == 2]

    def iter_fsar_records(self):
        """Genera (FsgTocItem, FsarReader) para todos los .FAR embebidos en DISC0.IMG."""
        from gh_suite.containers.freestyle.fsar import FsarReader

        for it in self.list_files():
            if it.size < 32:
                continue
            head = self.volume.read_at(it.byte_offset, 4)
            if head != b"FSAR":
                continue
            raw = self.read_item_bytes(it)
            yield it, FsarReader(raw, source_name=f"fsg_0x{it.hash_value:08x}.FAR")

    def find_xml_by_root_tag(self, root_tag: str) -> list[tuple[FsgTocItem, bytes]]:
        """Busca XMLs embebidos cuyo tag raíz coincida (ej. 'EnvironmentList', 'DJList')."""
        needle = f"<{root_tag}".encode("ascii")
        hits: list[tuple[FsgTocItem, bytes]] = []
        for it in self.list_files():
            if it.size < 16 or it.size > 2 * 1024 * 1024:
                continue
            peek = self.volume.read_at(it.byte_offset, min(it.size, 256))
            if b"<?xml" in peek and needle in peek:
                hits.append((it, self.read_item_bytes(it)))
        return hits
