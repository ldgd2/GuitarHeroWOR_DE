"""Bancos de instantaneas de luces de WoR (.snp dentro del pak de la zona, tipo de pak 0x639A19F2).

WoR no enciende las luces de una zona con los valores de sus nodos LevelLight: el sistema de luces aplica
instantaneas (snapshots) de este banco segun el <zona>_lightshow_mapping. Una zona sin .snp (todas las de
GHWT y los customs de GHWT:DE, que guardan las instantaneas en z_x_snp.qb) se queda a oscuras.

Formato (big endian). Verificado leyendo y reescribiendo byte a byte los .snp de todas las zonas de WoR.
  banco       'ssnapshotbank' (0xFE17E481), n, 0, 0, 0, offsets[n + 1] (desde el inicio de los datos; el
              ultimo es la tabla hash), relleno hasta 16
  instantanea 'csnapshotdata' (0x3F830E42), clave del nombre, m, 0, offsets[m] (desde el primer registro),
              relleno hasta 16, m registros (cada uno alineado a 16)
  registro    0x4BE5E3A5, clave del nodo LevelLight, 0, 0, 0, tipo (9 luz / 10 carcasa), 0, 0, clase de
              parametros, 0, 0, 0, pos (x, y, z, 1), quat (x, y, z, w), 0x01010000, 0, 0, 0, parametros:
              luz (0x90): color r g b a (0..1), intensidad, intensidad especular, 1.0, atenuacion inicio,
                  atenuacion fin, hotspot, field, 0
              carcasa (0xD8 + relleno): cono de luz volumetrico (se copia tal cual)
  tabla hash  tras el ultimo registro, en una posicion = 8 (mod 16): 0x300, 0, 'lst::hashtable' (0xEFDC8FD7), ceros hasta +0x308,
              offsets[n] de las cadenas, nombres de las instantaneas (ASCII terminados en \\0)
"""
from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass, field

BANK = 0xFE17E481
SNAP = 0x3F830E42
REC = 0x4BE5E3A5
HASHTABLE = 0xEFDC8FD7
PARAMS_LIGHT = 0x259AE4CE
PARAMS_HOUSING = 0x7166A8B8
TYPE_LIGHT, TYPE_HOUSING = 9, 10
SIZE = {TYPE_LIGHT: 0x90, TYPE_HOUSING: 0xD8}
PAK_TYPE = 0x639A19F2
HT_SIZE = 0x300
HT_STRINGS = 0x308


def qbkey(s: str) -> int:
    return (~zlib.crc32(s.lower().replace("/", "\\").encode())) & 0xFFFFFFFF


def _al(x: int) -> int:
    return (x + 15) & ~15


@dataclass
class Snapshot:
    name: str
    records: list[bytes] = field(default_factory=list)
    key: int = 0

    def __post_init__(self):
        if not self.key:
            self.key = qbkey(self.name)


def light_record(node: int, pos, quat, color, intensity: float, specular: float, atten_start: float,
                 atten_end: float, hotspot: float = 0.0, field_: float = 0.0) -> bytes:
    """Registro de luz (0x90). color en 0..1."""
    r = struct.pack(">12I", REC, node, 0, 0, 0, TYPE_LIGHT, 0, 0, PARAMS_LIGHT, 0, 0, 0)
    r += struct.pack(">4f", pos[0], pos[1], pos[2], 1.0)
    r += struct.pack(">4f", *quat)
    r += struct.pack(">4I", 0x01010000, 0, 0, 0)
    r += struct.pack(">4f", color[0], color[1], color[2], 1.0)
    r += struct.pack(">8f", intensity, specular, 1.0, atten_start, atten_end, hotspot, field_, 0.0)
    assert len(r) == 0x90
    return r


def record_info(rec: bytes) -> dict:
    w = struct.unpack_from(">6I", rec, 0)
    out = {"node": w[1], "type": w[5], "pos": struct.unpack_from(">3f", rec, 0x30),
           "quat": struct.unpack_from(">4f", rec, 0x40)}
    if w[5] == TYPE_LIGHT:
        f = struct.unpack_from(">8f", rec, 0x70)
        out.update(color=struct.unpack_from(">3f", rec, 0x60), intensity=f[0], specular=f[1], atten_start=f[3],
                   atten_end=f[4], hotspot=f[5], field=f[6])
    return out


def parse(d: bytes) -> list[Snapshot]:
    magic, n = struct.unpack_from(">II", d, 0)
    if magic != BANK:
        raise ValueError("no es un banco de instantaneas (ssnapshotbank)")
    offs = struct.unpack_from(f">{n + 1}I", d, 0x14)
    base = _al(0x14 + 4 * (n + 1))
    snaps = []
    for o in offs[:n]:
        so = base + o
        cls, key, m, _u = struct.unpack_from(">4I", d, so)
        if cls != SNAP:
            raise ValueError(f"instantanea esperada en {so:#x}")
        roffs = struct.unpack_from(f">{m}I", d, so + 0x10)
        rb = _al(so + 0x10 + 4 * m)
        recs = []
        for ro in roffs:
            t = struct.unpack_from(">I", d, rb + ro + 0x14)[0]
            recs.append(d[rb + ro: rb + ro + SIZE[t]])
        snaps.append(Snapshot("", recs, key))
    ht = base + offs[n]
    if struct.unpack_from(">3I", d, ht) != (HT_SIZE, 0, HASHTABLE):
        raise ValueError(f"tabla hash esperada en {ht:#x}")
    soffs = struct.unpack_from(f">{n}I", d, ht + HT_STRINGS)
    strs = ht + HT_STRINGS + 4 * n
    for s, o in zip(snaps, soffs):
        s.name = d[strs + o:d.index(b"\0", strs + o)].decode("latin1")
    return snaps


def build(snaps: list[Snapshot]) -> bytes:
    n = len(snaps)
    body = bytearray()
    offs = []
    for s in snaps:
        body += bytes(_al(len(body)) - len(body))
        offs.append(len(body))
        m = len(s.records)
        roffs, acc = [], 0
        for r in s.records:
            acc = _al(acc)
            roffs.append(acc)
            acc += len(r)
        hdr = struct.pack(">4I", SNAP, s.key, m, 0) + struct.pack(f">{m}I", *roffs)
        hdr += bytes(_al(len(hdr)) - len(hdr))
        recs = bytearray()
        for r, ro in zip(s.records, roffs):
            recs += bytes(ro - len(recs)) + r
        body += hdr + recs
    # la tabla hash va en una posicion = 8 (mod 16) del archivo, como en todos los bancos de WoR (acaban en un
    # registro de carcasa de 0xD8). Alineada a 16 el motor lee mal los nombres y cierra el juego al ordenar
    # las instantaneas (sub_821EE7C0 -> stricmp con un puntero invalido)
    head_len = _al(0x14 + 4 * (n + 1))
    body += bytes((8 - (head_len + len(body)) % 16) % 16)
    offs.append(len(body))
    head = struct.pack(">5I", BANK, n, 0, 0, 0) + struct.pack(f">{n + 1}I", *offs)
    head += bytes(_al(len(head)) - len(head))
    names = b""
    soffs = []
    for s in snaps:
        soffs.append(len(names))
        names += s.name.encode("latin1") + b"\0"
    ht = struct.pack(">3I", HT_SIZE, 0, HASHTABLE)
    ht += bytes(HT_STRINGS - len(ht)) + struct.pack(f">{n}I", *soffs) + names
    return bytes(head) + bytes(body) + ht
