"""Archivo de piezas de personaje de WoR: pak/archive/cas_pieces.pak.xen (indice) + cas_pieces.pab.xen (datos).

WoR no carga las mallas de personaje (CAS_Full_Body mesh = models/X/Y) como archivos sueltos: busca las piezas
models\\x\\y.skin y models\\x\\y.tex en este archivo por la clave de su ruta. Para que un personaje importado
tenga modelo hay que anadir sus piezas aqui.

Indice: filas de 32 bytes (big endian) y una ultima fila .last:
    tipo (clave de la extension: .skin, .tex...), offset en el .pab, tamano ocupado en el .pab,
    tamano descomprimido, clave de la ruta (models\\talent\\skeleton.skin), numero de bloques,
    tamano ocupado del PRIMER bloque (asi lo lee el juego; los siguientes van en cada cabecera), flags (0x200)
    .last: tipo 0x2CB3EF3B, offset = tamano total del .pab
Datos de cada pieza: cadena de bloques CHNK (cabecera de 0x80 bytes, deflate crudo de hasta 0x80000 bytes),
cada bloque alineado a 0x800; tras el ultimo, 0x800 de relleno (asi lo hace el disco).
Las filas van en orden de offset; las nuevas se anaden al final del .pab (el original se copia tal cual).
"""
from __future__ import annotations

import shutil
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

LAST = 0x2CB3EF3B
FLAG_CAS = 0x200
CHUNK = 0x80000
ALIGN = 0x800
HDR = 0x80


def qbkey(s: str) -> int:
    return (~zlib.crc32(s.lower().encode())) & 0xFFFFFFFF


def piece_key(mesh: str, ext: str) -> int:
    """Clave de la pieza de una malla: mesh 'models/talent/skeleton', ext '.skin' -> models\\talent\\skeleton.skin."""
    return qbkey(mesh.replace("/", "\\") + ext)


TYPE = {".skin": qbkey(".skin"), ".tex": qbkey(".tex"), ".ske": qbkey(".ske")}


@dataclass
class Row:
    type: int
    off: int
    size: int
    usize: int
    key: int
    chunks: int
    maxspan: int
    flags: int

    def pack(self) -> bytes:
        return struct.pack(">8I", self.type, self.off, self.size, self.usize, self.key, self.chunks,
                           self.maxspan, self.flags)


def read_index(pak: bytes) -> tuple[list[Row], Row]:
    rows = []
    o = 0
    while o + 32 <= len(pak):
        r = Row(*struct.unpack_from(">8I", pak, o))
        if r.type == LAST:
            return rows, r
        rows.append(r)
        o += 32
    raise ValueError("indice de cas_pieces sin fila .last")


def decode(blob: bytes) -> bytes:
    out = []
    p = 0
    while True:
        if blob[p:p + 4] != b"CHNK":
            raise ValueError(f"bloque CHNK esperado en {p:#x}")
        o, zs, nxt, _nl, _us, _oo = struct.unpack_from(">IIIIII", blob, p + 4)
        out.append(zlib.decompress(blob[p + o:p + o + zs], -15))
        if nxt == 0xFFFFFFFF:
            return b"".join(out)
        p += nxt


def read_piece(pab_path: Path, row: Row) -> bytes:
    with open(pab_path, "rb") as f:
        f.seek(row.off)
        return decode(f.read(row.size))


# Nivel de deflate de las piezas nuevas: 0 (bloques "stored"). Con piezas comprimidas (zlib 6 o 9) el
# descompresor del juego se sale del bufer con algunas (AV en sub_825CCF88 / sub_825CCFE0, p. ej. 2-D de Gorillaz)
# aunque la fila del indice lleve bien el tamano del primer bloque. Sin comprimir cargan todas; el tamano del
# archivo no es un problema (comprobado en el juego 2026-11-25).
LEVEL = 0


def encode(data: bytes) -> tuple[bytes, int, int]:
    """Pieza -> (bytes para el .pab, numero de bloques, tamano ocupado del primer bloque)."""
    parts = []
    for out_off in range(0, max(len(data), 1), CHUNK):
        raw = data[out_off:out_off + CHUNK]
        c = zlib.compressobj(LEVEL, zlib.DEFLATED, -15)
        z = c.compress(raw) + c.flush()
        span = (HDR + len(z) + ALIGN - 1) & ~(ALIGN - 1)
        parts.append((z, span, len(raw), out_off))
    blob = bytearray()
    for i, (z, span, usize, out_off) in enumerate(parts):
        last = i == len(parts) - 1
        nxt = 0xFFFFFFFF if last else span
        nl = 0 if last else parts[i + 1][1]
        hdr = b"CHNK" + struct.pack(">IIIIII", HDR, len(z), nxt, nl, usize, out_off)
        blob += hdr + bytes(HDR - len(hdr)) + z
        blob += bytes(span - (HDR + len(z)))
    blob += bytes(ALIGN)
    return bytes(blob), len(parts), parts[0][1]


def build(src_pak: Path, src_pab: Path, pieces: list[tuple[str, str, bytes]], out_pak: Path, out_pab: Path) -> int:
    """Copia el archivo original y anade las piezas (mesh, ext, datos). Las que ya esten (misma clave) se
    sustituyen por una copia nueva al final. Devuelve cuantas se anadieron."""
    pak = src_pak.read_bytes()
    rows, last = read_index(pak)
    if src_pab.stat().st_size != last.off:
        raise ValueError(f"{src_pab.name}: mide {src_pab.stat().st_size:#x} y el indice dice {last.off:#x}")
    new_keys = {piece_key(m, e) for m, e, _ in pieces}
    rows = [r for r in rows if r.key not in new_keys]
    out_pab.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_pab.with_suffix(out_pab.suffix + ".tmp")
    shutil.copyfile(src_pab, tmp)
    end = last.off
    with open(tmp, "ab") as f:
        for mesh, ext, data in pieces:
            blob, n, mx = encode(data)
            rows.append(Row(TYPE[ext], end, len(blob), len(data), piece_key(mesh, ext), n, mx, FLAG_CAS))
            f.write(blob)
            end += len(blob)
    last.off = end
    index = b"".join(r.pack() for r in rows) + last.pack()
    index += bytes((-len(index)) % 0x1000) if len(index) % 0x1000 else b""
    if len(index) > len(pak):
        # sospecha (2026-11-30): el juego cae al arrancar (AV en sub_825CCF88) cuando el indice pasa del
        # tamano del original (221184 bytes); con 32 personajes cabe y con 33 no. Sin confirmar.
        print(f"  AVISO cas_pieces: el indice ({len(index)} bytes, {len(rows)} piezas) supera el original "
              f"({len(pak)} bytes); el juego puede cerrarse al arrancar. Registra menos personajes.")
    index = index.ljust(max(len(index), len(pak)), b"\0")
    tmp.replace(out_pab)
    out_pak.write_bytes(index)
    return len(pieces)


def skin_format(data: bytes) -> str:
    """'wor' si la malla ya esta en formato de WoR/GH5 (materiales en 0x80), 'wt' si es de GHWT/GHWT:DE
    (materiales en 0x20), '?' si no se reconoce. Las de WT necesitan conversion antes de ir al archivo."""
    if len(data) >= 0x84 and data[4:8] == b"\xfa\xaa\xba\xca":
        if data[0x80:0x82] == b"\x04\x10" and not any(data[0x20:0x80]):
            return "wor"
        if data[0x20:0x22] == b"\x04\x10":
            return "wt"
    return "?"
