"""Lector de cabeceras Granny2 (.gr2) big-endian (Xbox 360) y little-endian."""
from __future__ import annotations

from dataclasses import dataclass
import struct

from gh_suite.containers.freestyle.shared.errors.exceptions import DjHeroFormatError

GR2_MAGIC_BE_X360 = bytes.fromhex("b595110e4bb5a56a502828eb04b37825")
GR2_MAGIC_LE_PC = bytes.fromhex("b867b0caf86db10f84728c7e5e19001e")


@dataclass(frozen=True)
class Gr2Info:
    endian: str
    header_size: int
    format_version: int
    total_size: int
    crc32: int
    section_count: int
    section_array_offset: int
    root_type_section: int
    root_type_offset: int
    root_node_section: int
    root_node_offset: int
    tag: int


def parse_gr2_header(raw: bytes) -> Gr2Info:
    if len(raw) < 72:
        raise DjHeroFormatError("Archivo .gr2 demasiado pequeño (< 72 bytes).")
    magic = raw[:16]
    if magic == GR2_MAGIC_BE_X360:
        endian = ">"
    elif magic == GR2_MAGIC_LE_PC:
        endian = "<"
    else:
        raise DjHeroFormatError(f"Firma .gr2 desconocida: {magic.hex()}")

    header_size, fmt_rev = struct.unpack_from(f"{endian}II", raw, 16)
    # Bloque de info estándar de Granny2 (desde offset 32)
    (
        version,
        total_size,
        crc32,
        sec_array_off,
        sec_count,
        root_type_sec,
        root_type_off,
        root_node_sec,
        root_node_off,
        tag,
    ) = struct.unpack_from(f"{endian}10I", raw, 32)

    return Gr2Info(
        endian="big" if endian == ">" else "little",
        header_size=header_size,
        format_version=version or fmt_rev,
        total_size=total_size,
        crc32=crc32,
        section_count=sec_count,
        section_array_offset=sec_array_off,
        root_type_section=root_type_sec,
        root_type_offset=root_type_off,
        root_node_section=root_node_sec,
        root_node_offset=root_node_off,
        tag=tag,
    )
