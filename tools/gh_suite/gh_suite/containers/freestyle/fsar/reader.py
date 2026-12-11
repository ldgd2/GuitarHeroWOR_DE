"""Lector binario para archivos `.FAR` con firma `FSAR`."""
from __future__ import annotations

from pathlib import Path
import struct
import zlib

from gh_suite.containers.freestyle.fsar.models import FsarEntry, FsarHeader
from gh_suite.containers.freestyle.shared.binary.stream import read_cstr, unpack_be
from gh_suite.containers.freestyle.shared.errors.exceptions import DjHeroFormatError

FSAR_MAGIC = b"FSAR"
ENTRY_SIZE = 0x120
HEADER_SIZE = 0x20


class FsarReader:
    """Lee y extrae entradas desde un archivo `.FAR` en disco o en memoria."""

    def __init__(self, data: bytes, source_name: str = "<memory>") -> None:
        self._data = data
        self.source_name = source_name
        self.header = self._parse_header()
        self.entries = self._parse_entries()

    @classmethod
    def from_file(cls, path: str | Path) -> "FsarReader":
        p = Path(path)
        return cls(p.read_bytes(), source_name=p.name)

    def _parse_header(self) -> FsarHeader:
        if len(self._data) < HEADER_SIZE:
            raise DjHeroFormatError(f"{self.source_name}: archivo demasiado pequeño para FSAR.")
        magic, version, data_offset, count = unpack_be(">4sIII", self._data, 0)
        if magic != FSAR_MAGIC:
            raise DjHeroFormatError(f"{self.source_name}: firma inválida {magic!r}, se esperaba b'FSAR'.")
        return FsarHeader(
            magic=magic.decode("ascii"),
            version=version,
            data_offset=data_offset,
            entry_count=count,
        )

    def _parse_entries(self) -> list[FsarEntry]:
        items: list[FsarEntry] = []
        base = HEADER_SIZE
        for idx in range(self.header.entry_count):
            start = base + idx * ENTRY_SIZE
            end = start + ENTRY_SIZE
            if end > len(self._data):
                raise DjHeroFormatError(f"{self.source_name}: tabla de entradas truncada en índice {idx}.")
            raw_entry = self._data[start:end]
            path = read_cstr(raw_entry[:256], 0).replace("\\", "/")
            u_size, c_size, rel_off, flags, _pad = struct.unpack(">QQQII", raw_entry[256:288])
            items.append(
                FsarEntry(
                    path=path,
                    size=u_size,
                    compressed_size=c_size,
                    offset=self.header.data_offset + rel_off,
                    compressed=(flags == 2),
                    flags=flags,
                )
            )
        return items

    def read_bytes(self, entry: FsarEntry) -> bytes:
        chunk = self._data[entry.offset : entry.offset + entry.compressed_size]
        if len(chunk) != entry.compressed_size:
            raise DjHeroFormatError(
                f"{self.source_name}: entrada truncada {entry.path} ({len(chunk)} != {entry.compressed_size})."
            )
        if entry.compressed:
            try:
                return zlib.decompress(chunk)
            except zlib.error as exc:
                raise DjHeroFormatError(f"{self.source_name}: error zlib en {entry.path}: {exc}") from exc
        return chunk

    def find(self, suffix_or_path: str) -> list[FsarEntry]:
        needle = suffix_or_path.replace("\\", "/").lower()
        return [e for e in self.entries if needle in e.path.lower()]

    def extract_all(self, output_dir: str | Path, extensions: tuple[str, ...] | None = None) -> list[Path]:
        out_root = Path(output_dir)
        written: list[Path] = []
        ext_set = {x.lower() for x in extensions} if extensions else None
        for entry in self.entries:
            if ext_set is not None and Path(entry.path).suffix.lower() not in ext_set:
                continue
            target = out_root / entry.path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(self.read_bytes(entry))
            written.append(target)
        return written
