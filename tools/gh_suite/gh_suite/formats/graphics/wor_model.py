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

ROOT = Path(__file__).resolve().parents[5]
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
    tangent: list[tuple[float, float, float]] = field(default_factory=list)
    bones: list[tuple[int, ...]] = field(default_factory=list)
    weights: list[tuple[float, ...]] = field(default_factory=list)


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


SKIN_TRAILER = bytes.fromhex("021400fe" "00000000" "00000014" "00000000") + bytes(16)

_SKIN_CAS_KEY = 0x62A30649
_RIGGED_CAS_KEY = 0xDA63ECC5


def _cas_piece(key: int) -> bytes:
    from gh_suite.containers.neversoft import cas_archive

    arch = ROOT / "re-wor" / "assets" / "data" / "pak" / "archive"
    rows, _ = cas_archive.read_index((arch / "cas_pieces.pak.xen").read_bytes())
    row = next((r for r in rows if r.key == key), None)
    if row is None:
        raise FileNotFoundError(f"No esta la plantilla de personaje 0x{key:08x} en {arch}")
    return cas_archive.read_piece(arch / "cas_pieces.pab.xen", row)


def skin_template() -> bytes:
    """Plantilla .skin real de personaje en cas_pieces (stride 24, flags 0x18569, pos float16)."""
    return _cas_piece(_SKIN_CAS_KEY)


def rigged_skin_template() -> bytes:
    """Plantilla .skin con esqueleto CAFEBAB4 y shader 0x852105c8 (0xda63ecc5)."""
    return _cas_piece(_RIGGED_CAS_KEY)


def _assign_wor_bone(x: float, y: float, z: float) -> int:
    """Asigna el hueso de GH_Rocker_Male mas cercano segun posicion T-pose (y arriba)."""
    if y >= 1.50 and abs(x) < 0.22:
        return 6   # Bone_Head
    if y >= 1.38 and abs(x) < 0.22:
        return 5   # Bone_Neck
    if y >= 1.15 and abs(x) < 0.22:
        return 4   # Bone_Chest
    if y >= 0.95 and abs(x) < 0.22:
        return 2   # Bone_Stomach_Lower
    if y >= 0.82 and abs(x) < 0.22:
        return 1   # Bone_Pelvis
    if y >= 1.0 and x >= 0.22:
        return 8 if x < 0.40 else (9 if x < 0.65 else 10)   # Bicep/Forearm/Palm_L
    if y >= 1.0 and x <= -0.22:
        return 12 if x > -0.40 else (13 if x > -0.65 else 14)  # Bicep/Forearm/Palm_R
    if x >= 0.0:
        return 15 if y >= 0.50 else (16 if y >= 0.20 else 17)  # Thigh/Knee/Ankle_L
    return 18 if y >= 0.50 else (19 if y >= 0.20 else 20)      # Thigh/Knee/Ankle_R


def decode_cafe_block(d: bytes, off: int = 0) -> tuple[tuple[int, int, int, int], list[tuple[tuple[int, int, int, int], list[tuple]]]]:
    """Decodifica un bloque CAFEBAB4 de X360. Devuelve ((c0,c1,c2,c3), [(b4, [(x,y,z,w1_u16,w0_u16,n_pk,t_pk,b_pk), ...])])."""
    if d[off : off + 16] != b"\xca\xfe\xba\xb4" * 4:
        raise ValueError("No es un bloque CAFEBAB4")
    c0, c1, c2, c3 = struct.unpack_from(">4I", d, off + 16)
    batches = []
    cur = off + 32
    for _ in range(c1 + c2 + c3):
        nv, b0, b1, b2, b3, nv2, marker = struct.unpack_from(">I4BII", d, cur)
        if nv != nv2 or marker != 0xFACEF000:
            raise ValueError(f"Cabecera de lote CAFEBAB4 invalida en {cur:#x}")
        cur += 16
        verts = []
        for _v in range(nv):
            x, y, z, w1, w0, npk, tpk, bpk, m1, m2 = struct.unpack_from(">3fHHIIIHH", d, cur)
            if (m1, m2) != (0xBAAD, 0xF00D):
                raise ValueError(f"Fin de vertice CAFEBAB4 invalido en {cur:#x}")
            verts.append((x, y, z, w1, w0, npk, tpk, bpk))
            cur += 32
        batches.append(((b0, b1, b2, b3), verts))
    return (c0, c1, c2, c3), batches


def encode_cafe_block(counts: tuple[int, int, int, int], batches: list[tuple[tuple[int, int, int, int], list[tuple]]]) -> bytes:
    """Codifica un bloque CAFEBAB4 de X360 identico al formato nativo de WoR."""
    out = bytearray(b"\xca\xfe\xba\xb4" * 4)
    out += struct.pack(">4I", *counts)
    for (b0, b1, b2, b3), verts in batches:
        nv = len(verts)
        out += struct.pack(">I4BII", nv, b0, b1, b2, b3, nv, 0xFACEF000)
        for x, y, z, w1, w0, npk, tpk, bpk in verts:
            out += struct.pack(">3fHHIIIHH", x, y, z, w1, w0, npk, tpk, bpk, 0xBAAD, 0xF00D)
    return bytes(out)


def _orthonormal_tbn(nn: tuple[float, float, float], tt: tuple[float, float, float] | None = None) -> tuple[int, int, int]:
    """Devuelve (normal_pk, tangent_pk, neg_binorm_pk) ortonormales como espera _cafe_pc_to_x360 en WoR."""
    nx, ny, nz = nn
    nl = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    nx, ny, nz = nx / nl, ny / nl, nz / nl
    if tt is not None:
        tx, ty, tz = tt
    else:
        tx, ty, tz = (1.0, 0.0, 0.0) if abs(nx) < 0.9 else (0.0, 1.0, 0.0)
    dot = tx * nx + ty * ny + tz * nz
    tx, ty, tz = tx - dot * nx, ty - dot * ny, tz - dot * nz
    tl = math.sqrt(tx * tx + ty * ty + tz * tz)
    if tl < 1e-6:
        ref = (1.0, 0.0, 0.0) if abs(nx) < 0.9 else (0.0, 1.0, 0.0)
        dot = ref[0] * nx + ref[1] * ny + ref[2] * nz
        tx, ty, tz = ref[0] - dot * nx, ref[1] - dot * ny, ref[2] - dot * nz
        tl = math.sqrt(tx * tx + ty * ty + tz * tz) or 1.0
    tx, ty, tz = tx / tl, ty / tl, tz / tl
    bx = ny * tz - nz * ty
    by = nz * tx - nx * tz
    bz = nx * ty - ny * tx
    return _pack_normal(nx, ny, nz), _pack_normal(tx, ty, tz), _pack_normal(-bx, -by, -bz)


def _quantize_weights_16(ws: tuple[float, ...]) -> tuple[int, int]:
    """Convierte (w0, [w1, [w2]]) a (w1_u16, w0_u16) tal que sumen <= 0xFFFF."""
    if len(ws) <= 1:
        return 0, 0xFFFF
    if len(ws) == 2:
        total = (ws[0] + ws[1]) or 1.0
        w0_q = max(0, min(0xFFFF, int(round((ws[0] / total) * 0xFFFF))))
        return 0xFFFF - w0_q, w0_q
    total = (ws[0] + ws[1] + ws[2]) or 1.0
    w0_q = max(0, min(0xFFFF, int(round((ws[0] / total) * 0xFFFF))))
    w1_q = max(0, min(0xFFFF - w0_q, int(round((ws[1] / total) * 0xFFFF))))
    return w1_q, w0_q


def build_rigged_skin(
    mesh: Mesh,
    name: str,
    tex_key: int,
    normal_key: int,
    spec_key: int,
) -> bytes:
    """Escena .skin de personaje con esqueleto CAFEBAB4 (flags 0x105ee, shader 0x852105c8) para WoR."""
    n = len(mesh.pos)
    if not n or not mesh.tris:
        raise ValueError(f"{name}: malla vacia")
    if n > MAX_VERTS or len(mesh.tris) > MAX_TRIS:
        raise ValueError(f"{name}: excede el limite por malla ({n} verts, {len(mesh.tris)} tris)")

    R = rigged_skin_template()
    T = skin_template()
    s_off = 0x200
    mat_off = 0x90
    mat_size = 0x160  # 16 + 0x150
    out = bytearray(T[:0x80])
    out += struct.pack(">BBHIQ", 4, 16, 1, mat_size, 0x00000010FFFFFFFF)
    out += R[0x90 : 0x90 + 0x150]
    out += bytes(s_off - len(out))

    out += T[0x280 : 0x280 + 0x220]
    out += R[8832 + 0x11E0 : 8832 + 0x11E0 + 32]
    sec_off = s_off + 0x90
    geom_off = s_off + 0xF0
    sm_off = s_off + 0x170
    uv_head = s_off + 0x220
    r_sm = 8832 + 656
    out[sm_off : sm_off + 144] = R[r_sm : r_sm + 144]

    has_skin = len(mesh.bones) == n and len(mesh.weights) == n
    has_tan = len(mesh.tangent) == n
    v_skin: list[tuple[int, tuple[int, int, int, int], int, int]] = []
    top_bone = 0
    for i in range(n):
        if has_skin:
            bw: dict[int, float] = {}
            for b, w in zip(mesh.bones[i], mesh.weights[i]):
                if w > 0.002:
                    bw[b] = bw.get(b, 0.0) + w
            if not bw:
                bw = {1: 1.0}
            top3 = sorted(bw.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
            bs = tuple(b for b, _ in top3)
            ws = tuple(w for _, w in top3)
        else:
            bs = (_assign_wor_bone(*mesh.pos[i]),)
            ws = (1.0,)
        top_bone = max(top_bone, max(bs))
        nb = len(bs)
        b4 = (*bs, *(0,) * (4 - nb))
        w1_q, w0_q = _quantize_weights_16(ws)
        v_skin.append((nb, b4, w1_q, w0_q))

    # Orden obligatorio en CAFEBAB4: primero lotes de 1 hueso, luego 2, luego 3
    order = sorted(range(n), key=lambda idx: (v_skin[idx][0], v_skin[idx][1], idx))
    inv_order = [0] * n
    for new_i, old_i in enumerate(order):
        inv_order[old_i] = new_i

    for idx_old in order:
        u, v = mesh.uv[idx_old]
        out += struct.pack(">2e", _half(u), _half(1.0 - v))
    out += bytes((-len(out)) % 128)

    ihead = len(out)
    out += R[8832 + 0x26A8 : 8832 + 0x26A8 + 32]
    idx_list = [inv_order[i] for t in mesh.tris for i in t]
    if max(idx_list) >= n:
        raise ValueError(f"{name}: indice fuera de rango")
    out += struct.pack(f">{len(idx_list)}H", *idx_list)
    # Alinear cafe_off a 4096 bytes RELATIVO a s_off (como _cafe_pc_to_x360 y merge_scenes)
    out += bytes((-(len(out) - s_off)) % 4096)

    batches_by_nb: dict[int, list[tuple[tuple[int, int, int, int], list[tuple]]]] = {1: [], 2: [], 3: []}
    cur_key: tuple[int, tuple[int, int, int, int]] | None = None
    cur_verts: list[tuple] = []
    for old_i in order:
        nb, b4, w1_q, w0_q = v_skin[old_i]
        key = (nb, b4)
        if key != cur_key or len(cur_verts) >= 256:
            if cur_verts and cur_key is not None:
                batches_by_nb[cur_key[0]].append((cur_key[1], cur_verts))
            cur_key = key
            cur_verts = []
        p = mesh.pos[old_i]
        nn = mesh.normal[old_i]
        tt = mesh.tangent[old_i] if has_tan else None
        npk, tpk, bpk = _orthonormal_tbn(nn, tt)
        cur_verts.append((p[0], p[1], p[2], w1_q, w0_q, npk, tpk, bpk))
    if cur_verts and cur_key is not None:
        batches_by_nb[cur_key[0]].append((cur_key[1], cur_verts))

    all_batches = batches_by_nb[1] + batches_by_nb[2] + batches_by_nb[3]
    counts = (0, len(batches_by_nb[1]), len(batches_by_nb[2]), len(batches_by_nb[3]))
    cafe_off = len(out) - s_off
    out += encode_cafe_block(counts, all_batches)
    out += bytes((-len(out)) % 128)
    data_end = len(out)
    # Cola de las escenas con pesos: toda .skin de cas_pieces con bloques CAFEBAB4 termina con esta tabla
    # (021400fe, n entradas de 0x14 bytes; n = 0 casi siempre) y la palabra 0 del archivo apunta a 128 bytes
    # antes de ella. Sin ella el juego trata la malla como estatica: queda en pose de reposo y sin luz.
    out += SKIN_TRAILER

    lo, hi, c, r = _bounds(mesh.pos)
    box = struct.pack(">8f", *lo, 0.0, *hi, 0.0)
    sphere = struct.pack(">4f", *c, r)
    mat_key, sec_key = qbkey(f"{name}_mat"), qbkey(f"{name}_sector")
    struct.pack_into(">I", out, mat_off, mat_key)
    # Orden de las texturas del shader 0x852105c8 en WoR: normal, color, especular (asi van en las piezas del juego
    # y en las de GH5/WT). Con el color primero el personaje salia negro (el color hacia de mapa de normales).
    struct.pack_into(">3I", out, mat_off + 0x140, normal_key, tex_key, spec_key)
    # Parametros del material como los de un personaje que se ve bien en el juego (Gerard Way, mismo shader). La
    # plantilla traia mezcla 2/3 en +0xA4/+0xA8 y ps5/ps6 a cero: el cuerpo salia negro y solo se veian los brillos.
    struct.pack_into(">I", out, mat_off + 0x9C, 0x42)
    struct.pack_into(">II", out, mat_off + 0xA4, 0, 0)
    ps_o = mat_off + struct.unpack_from(">I", out, mat_off + 0x84)[0]
    for i, v in enumerate(((1.0, 1.0, 1.0, 1.0), (1.0, 1.0, 1.0, 1.0), (1.0, 1.0, 1.0, 1.0), (0.0, 0.0, 0.0, 0.0),
                           (0.0, 0.0, 0.0, 0.0), (0.2, 0.2, 0.2, 1.0), (1.0, 1.0, 1.0, 1.0))):
        struct.pack_into(">4f", out, ps_o + 16 * i, *v)
    out[s_off : s_off + 32] = box
    out[s_off + 0x20 : s_off + 0x30] = sphere
    struct.pack_into(">I", out, s_off + 0x3C, data_end - 128)
    struct.pack_into(">I", out, 0, data_end - 128)
    struct.pack_into(">I", out, s_off + 0x78, 0xFFFFFFFF)
    struct.pack_into(">I", out, sec_off + 4, sec_key)
    out[sec_off + 0x40 : sec_off + 0x50] = sphere
    out[geom_off + 0x10 : geom_off + 0x30] = box
    out[sm_off : sm_off + 16] = sphere
    struct.pack_into(">IBBH", out, sm_off + 0x10, 0, 0, 0, 0)
    struct.pack_into(">IBBH", out, sm_off + 0x18, uv_head - s_off, 4, 0, n)
    struct.pack_into(">I", out, sm_off + 0x30, ihead - s_off)
    struct.pack_into(">I", out, sm_off + 0x3C, 2 * len(idx_list))
    struct.pack_into(">I", out, sm_off + 0x50, mat_key)
    struct.pack_into(">II", out, sm_off + 0x64, 4, cafe_off)
    struct.pack_into(">HH", out, sm_off + 0x7A, len(idx_list), n)
    out[sm_off + 0x84] = top_bone
    return bytes(out)


def build_skin(
    mesh: Mesh,
    name: str,
    tex_key: int,
    diffuse=(1.0, 1.0, 1.0, 1.0),
) -> bytes:
    """Escena .skin de personaje para WoR (flags 0x18569, pos float16, D_1VertexColorOnly) compatible con cas_pieces."""
    n = len(mesh.pos)
    if not n or not mesh.tris:
        raise ValueError(f"{name}: malla vacia")
    if n > MAX_VERTS or len(mesh.tris) > MAX_TRIS:
        raise ValueError(f"{name}: excede el limite por malla ({n} verts, {len(mesh.tris)} tris)")

    Tz = template()
    T = skin_template()
    s_off = S
    mat_off = MAT
    sec_off = s_off + 0x90
    geom_off = s_off + 0xF0
    sm_off = s_off + 0x170
    vhead = s_off + 0x220
    vdata = vhead + 32
    t_ihead = 0x4570

    out = bytearray(Tz[:s_off]) + bytearray(T[0x280 : 0x280 + 0x220 + 32])
    tangent_def = _pack_normal(0.0, 1.0, 0.0)
    for p, nn, c, uv in zip(mesh.pos, mesh.normal, mesh.color, mesh.uv):
        argb = (_c8(c[3]) << 24) | (_c8(c[0] / 2) << 16) | (_c8(c[1] / 2) << 8) | _c8(c[2] / 2)
        out += struct.pack(
            ">4eIII2e",
            _half(p[0]),
            _half(p[1]),
            _half(p[2]),
            1.0,
            _pack_normal(*nn),
            tangent_def,
            argb,
            _half(uv[0]),
            _half(1.0 - uv[1]),
        )
    out += bytes((-len(out)) % 128)
    ihead = len(out)
    out += T[t_ihead : t_ihead + 32]
    idx = [i for t in mesh.tris for i in t]
    if max(idx) >= n:
        raise ValueError(f"{name}: indice fuera de rango")
    out += struct.pack(f">{len(idx)}H", *idx)
    out += bytes((-len(out)) % 128)
    data_end = len(out)

    lo, hi, c, r = _bounds(mesh.pos)
    box = struct.pack(">8f", *lo, 0.0, *hi, 0.0)
    sphere = struct.pack(">4f", *c, r)
    mat_key, sec_key = qbkey(f"{name}_mat"), qbkey(f"{name}_sector")
    struct.pack_into(">I", out, mat_off, mat_key)
    struct.pack_into(">4f", out, mat_off + 0xD0, *(2.0 * diffuse[i] for i in range(3)), diffuse[3])
    struct.pack_into(">I", out, mat_off + 0xE0, tex_key)
    out[s_off : s_off + 32] = box
    out[s_off + 0x20 : s_off + 0x30] = sphere
    struct.pack_into(">I", out, s_off + 0x3C, data_end - 128)
    struct.pack_into(">I", out, s_off + 0x78, 0xFFFFFFFF)
    struct.pack_into(">I", out, sec_off + 4, sec_key)
    out[sec_off + 0x40 : sec_off + 0x50] = sphere
    out[geom_off + 0x10 : geom_off + 0x30] = box
    out[sm_off : sm_off + 16] = sphere
    struct.pack_into(">IBBH", out, sm_off + 0x10, vhead - s_off, STRIDE, 0, n)
    struct.pack_into(">I", out, sm_off + 0x30, ihead - s_off)
    struct.pack_into(">I", out, sm_off + 0x3C, 2 * len(idx))
    struct.pack_into(">I", out, sm_off + 0x50, mat_key)
    struct.pack_into(">HH", out, sm_off + 0x7A, len(idx), n)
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
                if len(mesh.tangent) == len(mesh.pos):
                    cur.tangent.append(mesh.tangent[i])
                if len(mesh.bones) == len(mesh.pos) and len(mesh.weights) == len(mesh.pos):
                    cur.bones.append(mesh.bones[i])
                    cur.weights.append(mesh.weights[i])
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
