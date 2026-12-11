"""Decodificadores de escenas y entidades FreeStyleGames (.msb, .cent, .wld)."""
from __future__ import annotations

from dataclasses import dataclass
import struct
import xml.etree.ElementTree as ET

from gh_suite.containers.freestyle.shared.errors.exceptions import DjHeroFormatError

FSG_STAR_MAGIC = b"FSG*"


@dataclass(frozen=True)
class MsbHeader:
    magic: str
    file_size: int
    platform_tag: str
    section_count: int
    version: int
    header_offset: int
    data_end: int


@dataclass(frozen=True)
class CentInfo:
    entity_path: str
    property_count: int


def parse_msb_header(raw: bytes) -> MsbHeader:
    if len(raw) < 32:
        raise DjHeroFormatError("Archivo .msb demasiado pequeño (< 32 bytes).")
    magic, file_size, tag, sec_count, version, _u1, hdr_off, data_end = struct.unpack_from(
        ">4sI4sIIIII", raw, 0
    )
    if magic != FSG_STAR_MAGIC:
        raise DjHeroFormatError(f"Firma .msb inválida: {magic!r}")
    return MsbHeader(
        magic=magic.decode("ascii"),
        file_size=file_size,
        platform_tag=tag.decode("ascii", errors="replace"),
        section_count=sec_count,
        version=version,
        header_offset=hdr_off,
        data_end=data_end,
    )


def parse_cent(raw: bytes) -> CentInfo:
    if len(raw) < 8:
        raise DjHeroFormatError("Archivo .cent demasiado pequeño.")
    path_len = struct.unpack_from(">I", raw, 0)[0]
    if 4 + path_len > len(raw):
        raise DjHeroFormatError("Longitud de ruta inválida en .cent.")
    ent_path = raw[4 : 4 + path_len].rstrip(b"\x00").decode("utf-8", errors="replace")
    pos = (4 + path_len + 3) & ~3
    prop_count = struct.unpack_from(">I", raw, pos)[0] if pos + 4 <= len(raw) else 0
    return CentInfo(entity_path=ent_path, property_count=prop_count)


def parse_wld_xml(raw: bytes) -> dict:
    root = ET.fromstring(raw.decode("utf-8", errors="replace"))
    return {
        "root_tag": root.tag,
        "child_count": len(list(root)),
        "child_tags": sorted({c.tag for c in root}),
    }
