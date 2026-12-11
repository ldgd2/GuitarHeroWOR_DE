"""Primitivas de lectura binaria big-endian y volúmenes multiparte."""
from __future__ import annotations

from pathlib import Path
import struct

from gh_suite.containers.freestyle.shared.contracts.models import GameSource
from gh_suite.containers.freestyle.shared.errors.exceptions import DjHeroFormatError


class MultiPartReader:
    """Permite leer offsets continuos a través de `DISC0.IMG.part0`, `.part1`, ..."""

    def __init__(self, parts: list[Path] | tuple[Path, ...]) -> None:
        if not parts:
            raise DjHeroFormatError("Se requiere al menos un archivo de volumen.")
        self._parts: list[tuple[Path, int, int]] = []
        cursor = 0
        for p in parts:
            size = p.stat().st_size
            self._parts.append((p, cursor, cursor + size))
            cursor += size
        self.total_size = cursor

    def read_at(self, offset: int, size: int) -> bytes:
        if offset < 0 or size < 0 or offset + size > self.total_size:
            raise DjHeroFormatError(
                f"Lectura fuera de rango: offset={offset}, size={size}, total={self.total_size}"
            )
        if size == 0:
            return b""

        chunks: list[bytes] = []
        remaining = size
        pos = offset
        for path, start, end in self._parts:
            if pos >= end:
                continue
            local_off = pos - start
            take = min(remaining, end - pos)
            with path.open("rb") as fh:
                fh.seek(local_off)
                chunks.append(fh.read(take))
            pos += take
            remaining -= take
            if remaining == 0:
                break
        return b"".join(chunks)


def read_cstr(buf: bytes, offset: int = 0) -> str:
    end = buf.find(b"\x00", offset)
    raw = buf[offset:] if end < 0 else buf[offset:end]
    return raw.decode("utf-8", errors="replace")


def unpack_be(fmt: str, buf: bytes, offset: int = 0) -> tuple:
    sz = struct.calcsize(fmt)
    if offset + sz > len(buf):
        raise DjHeroFormatError(f"Buffer insuficiente para formato {fmt!r}")
    return struct.unpack_from(fmt, buf, offset)


def detect_game_source(root: str | Path) -> GameSource:
    base = Path(root)
    if not base.exists():
        raise DjHeroFormatError(f"Ruta inexistente: {base}")

    x360 = base / "X360"
    common_xml = base / "common" / "Xml"
    far_dir = x360 / "FAR"
    disc_parts = tuple(sorted(x360.glob("DISC0.IMG.part*"))) if x360.exists() else ()

    title = "DJ Hero 2" if disc_parts else "DJ Hero"
    return GameSource(
        root=base,
        title=title,
        has_common_xml=common_xml.is_dir(),
        has_far_dir=far_dir.is_dir(),
        disc_parts=disc_parts,
    )
