"""Modelos 3D nuevos para Warriors of Rock (.mdl + .tex de X360), a partir de triangulos (p. ej. de Blender).

Plantilla: el cubo estatico de zones/Z_Visualizer.pak.xen (models\\...  clave 0x33182744): una escena con un
sector, una malla y un material "D_1VertexColorOnly" (0x295D9C09: textura x color de vertice, sin luces). Se
conserva todo menos la geometria, las cajas y esferas de recorte, las claves y el arbol QTRE (las .skin del
juego no lo llevan; con el del cubo el motor recortaria mal la malla nueva).

Disposicion en la plantilla (offsets absolutos; S = 0x180 inicio del CScene):
  0x090 material: +0 clave, +0xD0 color difuso (vec4, "Diffuse Color"), +0xE0 clave de la textura
  S+0x00 caja (min, max vec4), S+0x20 esfera, S+0x3C fin de datos (-32), S+0x78 QTRE (-1 = no hay)
  S+0x090 sector: +4 nombre, +0x40 esfera     S+0x0F0 CGeom: +0x10 caja
  S+0x170 sMesh: +0 esfera, +0x10 off/stride/cnt, +0x30 indices, +0x3C bytes de indices, +0x50 material,
                 +0x7A numero de indices, +0x7C numero de vertices
  Cada bufer (vertices en S+0x220, indices) va detras de 32 bytes de relleno fijo (iguales en todas las mallas)
Vertice (24 bytes, flags 0x00010078): posicion 3 x f32, normal empaquetada (11/11/10), color ARGB, UV 2 x half
(v invertida: 1 - v de Blender). Lista de triangulos (prim 0x102), indices u16: hasta 65535 vertices y 21845 triangulos por malla.
Coordenadas de WoR: Y arriba. Desde Blender (Z arriba): (x, y, z) -> (x, z, -y).
"""
from __future__ import annotations

import math
import struct
from dataclasses import dataclass, field
from pathlib import Path

from gh_scene import _pack_normal, layout
from wor_pak import read_pak
from wt_chart import qbkey

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PAK = ROOT / "re-wor" / "assets" / "data" / "zones" / "Z_Visualizer.pak.xen"
TEMPLATE_KEY = 0x33182744
TEMPLATE_SIZE = 0x880
MAX_VERTS = 0xFFFF
MAX_TRIS = 0xFFFF // 3        # el numero de indices de la malla tambien es u16
STRIDE = 24
FLAGS = 0x00010078

S = 0x180
MAT = 0x90
SECTOR = S + 0x90
CGEOM = S + 0xF0
SMESH = S + 0x170
VHEAD = S + 0x220
VDATA = VHEAD + 32
T_IHEAD, T_DATA_END = 0x600, 0x820


def template() -> bytes:
    for e in read_pak(TEMPLATE_PAK.read_bytes())[0]:
        if e.fullname == TEMPLATE_KEY:
            d = e.data
            L = layout(d)
            if (len(d), L.scene, L.mesh_count, L.sector_count) != (TEMPLATE_SIZE, S, 1, 1) or \
                    struct.unpack_from(">I", d, SMESH + 0x24)[0] != FLAGS:
                raise ValueError("el cubo de Z_Visualizer no es el esperado")
            return d
    raise FileNotFoundError(f"no esta la plantilla en {TEMPLATE_PAK}")


@dataclass
class Mesh:
    """Triangulos ya en coordenadas de WoR. color = (r, g, b, a) 0..1 por vertice; uv con v de Blender."""
    pos: list[tuple[float, float, float]] = field(default_factory=list)
    normal: list[tuple[float, float, float]] = field(default_factory=list)
    color: list[tuple[float, float, float, float]] = field(default_factory=list)
    uv: list[tuple[float, float]] = field(default_factory=list)
    tris: list[tuple[int, int, int]] = field(default_factory=list)


def _bounds(pos):
    lo = [min(p[i] for p in pos) for i in range(3)]
    hi = [max(p[i] for p in pos) for i in range(3)]
    c = [(a + b) / 2 for a, b in zip(lo, hi)]
    r = max(math.dist(c, p) for p in pos)
    return lo, hi, c, r


def _c8(v: float) -> int:
    return max(0, min(255, round(v * 255)))


def _half(v: float) -> float:
    return max(-65504.0, min(65504.0, v))


def build_mdl(mesh: Mesh, name: str, tex_key: int, diffuse=(1.0, 1.0, 1.0, 1.0)) -> bytes:
    """Escena .mdl de WoR con una malla. tex_key = clave de la textura (en el .tex de build_tex). El color del
    vertice se guarda a la mitad y el material lo multiplica por 2 x diffuse, como la plantilla del juego."""
    n = len(mesh.pos)
    if not n or not mesh.tris:
        raise ValueError(f"{name}: malla vacia")
    if n > MAX_VERTS:
        raise ValueError(f"{name}: {n} vertices (maximo {MAX_VERTS} por malla; usa split_mesh)")
    if len(mesh.tris) > MAX_TRIS:
        raise ValueError(f"{name}: {len(mesh.tris)} triangulos (maximo {MAX_TRIS} por malla; usa split_mesh)")
    for lst, what in ((mesh.normal, "normales"), (mesh.color, "colores"), (mesh.uv, "UV")):
        if len(lst) != n:
            raise ValueError(f"{name}: {len(lst)} {what} para {n} vertices")
    T = template()
    out = bytearray(T[:VDATA])
    for p, nn, c, uv in zip(mesh.pos, mesh.normal, mesh.color, mesh.uv):
        argb = (_c8(c[3]) << 24) | (_c8(c[0] / 2) << 16) | (_c8(c[1] / 2) << 8) | _c8(c[2] / 2)
        out += struct.pack(">3fII2e", *p, _pack_normal(*nn), argb, _half(uv[0]), _half(1.0 - uv[1]))
    out += bytes((-len(out)) % 128)
    ihead = len(out)
    out += T[T_IHEAD:T_IHEAD + 32]
    idx = [i for t in mesh.tris for i in t]
    if max(idx) >= n:
        raise ValueError(f"{name}: indice fuera de rango")
    out += struct.pack(f">{len(idx)}H", *idx)
    out += bytes((-len(out)) % 128)
    data_end = len(out)
    out += T[T_DATA_END:]

    lo, hi, c, r = _bounds(mesh.pos)
    box = struct.pack(">8f", *lo, 0.0, *hi, 0.0)
    sphere = struct.pack(">4f", *c, r)
    mat_key, sec_key = qbkey(f"{name}_mat"), qbkey(f"{name}_sector")
    struct.pack_into(">I", out, MAT, mat_key)
    struct.pack_into(">4f", out, MAT + 0xD0, *(2.0 * diffuse[i] for i in range(3)), diffuse[3])
    struct.pack_into(">I", out, MAT + 0xE0, tex_key)
    out[S:S + 32] = box
    out[S + 0x20:S + 0x30] = sphere
    struct.pack_into(">I", out, S + 0x3C, data_end - 32)
    struct.pack_into(">I", out, S + 0x78, 0xFFFFFFFF)
    struct.pack_into(">I", out, SECTOR + 4, sec_key)
    out[SECTOR + 0x40:SECTOR + 0x50] = sphere
    out[CGEOM + 0x10:CGEOM + 0x30] = box
    out[SMESH:SMESH + 16] = sphere
    struct.pack_into(">IBBH", out, SMESH + 0x10, VHEAD - S, STRIDE, 0, n)
    struct.pack_into(">I", out, SMESH + 0x30, ihead - S)
    struct.pack_into(">I", out, SMESH + 0x3C, 2 * len(idx))
    struct.pack_into(">I", out, SMESH + 0x50, mat_key)
    struct.pack_into(">HH", out, SMESH + 0x7A, len(idx), n)
    return bytes(out)


def read_mdl(d: bytes) -> Mesh:
    """Lee la malla de un .mdl hecho con build_mdl (o de la plantilla). Para las pruebas."""
    off, stride, _, n = struct.unpack_from(">IBBH", d, SMESH + 0x10)
    ioff = struct.unpack_from(">I", d, SMESH + 0x30)[0]
    nidx = struct.unpack_from(">H", d, SMESH + 0x7A)[0]
    m = Mesh()
    for v in range(n):
        o = S + off + 32 + v * stride
        x, y, z, nn, argb, u, w = struct.unpack_from(">3fII2e", d, o)
        sx = lambda val, bits, sc: (val - (1 << bits) if val & (1 << (bits - 1)) else val) / sc  # noqa: E731
        m.pos.append((x, y, z))
        m.normal.append((sx(nn & 0x7FF, 11, 1023.0), sx((nn >> 11) & 0x7FF, 11, 1023.0), sx(nn >> 22, 10, 511.0)))
        m.color.append((2 * ((argb >> 16) & 255) / 255, 2 * ((argb >> 8) & 255) / 255, 2 * (argb & 255) / 255,
                        (argb >> 24) / 255))
        m.uv.append((u, 1.0 - w))
    idx = struct.unpack_from(f">{nidx}H", d, S + ioff + 32)
    m.tris = [tuple(idx[i:i + 3]) for i in range(0, nidx, 3)]
    return m


def split_mesh(mesh: Mesh, limit: int = MAX_VERTS, max_tris: int = MAX_TRIS) -> list[Mesh]:
    """Parte una malla en trozos de como mucho `limit` vertices y `max_tris` triangulos (cada trozo, su .mdl)."""
    if len(mesh.pos) <= limit and len(mesh.tris) <= max_tris:
        return [mesh]
    parts, cur, remap = [], Mesh(), {}
    for t in mesh.tris:
        if len(remap) + 3 > limit or len(cur.tris) >= max_tris:
            parts.append(cur)
            cur, remap = Mesh(), {}
        tri = []
        for i in t:
            if i not in remap:
                remap[i] = len(cur.pos)
                cur.pos.append(mesh.pos[i]); cur.normal.append(mesh.normal[i])  # noqa: E702
                cur.color.append(mesh.color[i]); cur.uv.append(mesh.uv[i])  # noqa: E702
            tri.append(remap[i])
        cur.tris.append(tuple(tri))
    if cur.tris:
        parts.append(cur)
    return parts


# ---------------------------------------------------------------- texturas
PNG_MAGIC = b"\x89PNG"


def pc_tex(images: list[tuple[int, bytes]]) -> bytes:
    """.tex de PC con imagenes PNG/JPEG dentro [(clave, bytes)] (gh_tex.pc_to_x360 las pasa a DXT de X360)."""
    from gh_tex import ENTRY, MAGIC
    n = len(images)
    tbl = 0x1C + 4 * (6 * n + 7)
    head = bytearray(struct.pack(">IHHIIIII", MAGIC, 0x011C, n, tbl, tbl + 44 * n, 0xFFFFFFFF, n.bit_length(), 0x1C))
    head += bytes([0xEF]) * (tbl - len(head))
    data_at = tbl + ENTRY * n + 4 * n
    table, blob = bytearray(), bytearray()
    for key, data in images:
        w, h = _image_size(data)
        e = struct.pack(">HBBIHHHHHHBBBBIIII", 0x0A28, 0x13, 0, key, w, h, 1, w, h, 1, 1, 32, 0, 0,
                        0, data_at + len(blob), len(data), 0)
        assert len(e) == ENTRY
        table += e
        blob += data
    return bytes(head + table + bytes(4 * n) + blob)


def _image_size(data: bytes) -> tuple[int, int]:
    import io
    from PIL import Image
    with Image.open(io.BytesIO(data)) as im:
        return im.size


def build_tex(images: list[tuple[int, bytes]], max_size: int = 1024) -> bytes:
    """.tex de X360 (DXT, tiled) como los del juego."""
    from gh_tex import pc_to_x360
    return pc_to_x360(pc_tex(images), max_size=max_size, compress=True)


def white_png(size: int = 8) -> bytes:
    import io
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGBA", (size, size), (255, 255, 255, 255)).save(b, "PNG")
    return b.getvalue()
