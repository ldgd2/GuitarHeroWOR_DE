"""Piezas que se copian tal cual del juego de origen (mismo motor que WoR), sin volver a escribirlas.

  guiones()   scripts y tablas ya compilados (animaciones de los menus, dibujos del visualizador) -> un .qb
  texturas()  unas pocas texturas de un diccionario .tex grande de X360 -> un .tex pequeno
"""
from __future__ import annotations

import struct

from juego import Falta, Juego
from qb_io import QbFile
from wt_chart import qbkey
from gh_tex import D3D_HEADER, ENTRY, MAGIC, PAGE

QB_PAK = "PAK/qb.pak.xen"


def guiones(j: Juego, nombres: list[str], archivo: str) -> bytes:
    """Un .qb con los simbolos pedidos del qb.pak del juego, en el mismo orden."""
    claves = {qbkey(n): n for n in nombres}
    hay, cabecera = {}, b""
    rows, pab = j._partido(QB_PAK)
    buscadas = {struct.pack(">I", k) for k in claves}
    for o, r in rows:
        d = pab[o:o + r[2]]
        if r[0] != qbkey(".qb") or not any(b in d for b in buscadas):
            continue
        q = QbFile(d)
        for it in q.items:
            if it.name in claves and it.name not in hay:
                hay[it.name] = it
                cabecera = cabecera or q.header
    if faltan := [n for k, n in claves.items() if k not in hay]:
        raise Falta(f"scripts {', '.join(faltan)}")
    out = QbFile()
    out.header, out.file_key = cabecera, qbkey(archivo)
    out.items = [hay[k] for k in claves]
    return out.build()


def texturas(tex: bytes, claves: list[int]) -> bytes:
    """Las texturas `claves` de un .tex de X360."""
    n, tbl = struct.unpack_from(">HI", tex, 6)
    if struct.unpack_from(">I", tex)[0] != MAGIC:
        raise ValueError("no es un .tex")
    filas = {struct.unpack_from(">I", tex, tbl + i * ENTRY + 4)[0]: tex[tbl + i * ENTRY:tbl + (i + 1) * ENTRY] for i in range(n)}
    if faltan := [f"{k:08x}" for k in claves if k not in filas]:
        raise Falta(f"texturas {', '.join(faltan)}")
    d3d_ini = tbl + len(claves) * ENTRY
    d3d_fin = d3d_ini + len(claves) * D3D_HEADER
    datos_ini = (d3d_fin + PAGE - 1) // PAGE * PAGE
    cab = bytearray(tex[:tbl])
    struct.pack_into(">H", cab, 6, len(claves))
    struct.pack_into(">I", cab, 12, d3d_fin)
    tabla, d3d, datos = bytearray(), bytearray(), bytearray()
    for i, k in enumerate(claves):
        e = bytearray(filas[k])
        mips, cab_d3d, tam, nivel0 = struct.unpack_from(">IIII", e, 24)     # el nivel 0 y sus mipmaps van seguidos
        base = datos_ini + len(datos)
        datos += tex[nivel0:nivel0 + tam]
        datos += bytes(-len(datos) % PAGE)
        struct.pack_into(">IIII", e, 24, base + mips - nivel0, d3d_ini + i * D3D_HEADER, tam, base)
        c = tex[cab_d3d:cab_d3d + D3D_HEADER]
        tabla, d3d = tabla + e, d3d + c
    out = cab + tabla + d3d
    return bytes(out + bytes(datos_ini - len(out)) + datos)
