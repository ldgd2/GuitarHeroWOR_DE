"""Escenas/mallas de Neversoft (.scn.xen / .skin.xen / .mdl.xen) de GH World Tour y Warriors of Rock (X360).

Formato documentado a partir de los importadores de NXTools (gitgud.io/fretworks/nxtools,
formats/fmt_ghscene_import.py, fmt_ghwtscene_import.py, fmt_ghworscene_import.py). Big-endian:

  cabecera      u32 offset de las "disqualifiers" (+32; 0xFFFFFFFF = no hay) y 28 bytes.
                WT: la lista de materiales empieza en 32. WoR: en 128 (bytes 32..127 a cero).
  materiales    u8 version (4), u8 16, u16 numero, u32 tamano de la lista, u32, u32, materiales...
                WT: detras, 0xBABEFACE + u32 n + n bytes de relleno. WoR: alineado a 128.
  CScene        todos sus offsets son relativos a su inicio (off_scene): sectores, CGeom, sMesh,
                y dentro de cada sMesh los de UV, caras y vertices ("submesh cafe").
  sMesh         WT 112 bytes, WoR 144 bytes, con los campos en otro orden (ver SMESH_*).
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

BABEFACE = 0xBABEFACE


def u32(d, o):
    return struct.unpack_from(">I", d, o)[0]


@dataclass
class Layout:
    mat_start: int
    mat_version: int
    mat_count: int
    mat_size: int
    scene: int            # off_scene (absoluto)
    sector_count: int
    mesh_count: int
    off_sector: int       # relativos a scene
    off_geom: int
    off_mesh: int
    dq: int               # campo 0 del archivo
    pad_after_mats: tuple  # (offset, tamano) del relleno entre materiales y CScene


def detect(d: bytes) -> str:
    """'wt' | 'wor' | '?' segun donde empieza la lista de materiales."""
    if len(d) < 140:
        return "?"
    if d[32] == 4 and d[33] == 16:
        return "wt"
    if d[32] == 0 and d[128] == 4 and d[129] == 16:
        return "wor"
    return "?"


def layout(d: bytes) -> Layout:
    kind = detect(d)
    if kind == "?":
        raise ValueError("no es una escena de GHWT/WoR")
    ms = 32 if kind == "wt" else 128
    ver, _sixteen, cnt = d[ms], d[ms + 1], struct.unpack_from(">H", d, ms + 2)[0]
    size = u32(d, ms + 4)
    o = ms + size
    if u32(d, o) == BABEFACE:
        n = u32(d, o + 4)
        pad = (o, 8 + n)
        scene = o + 8 + n
    else:
        scene = (o + 127) & ~127
        pad = (o, scene - o)
    s = scene
    return Layout(ms, ver, cnt, size, scene,
                  sector_count=u32(d, s + 0x6C), mesh_count=u32(d, s + 0x4C),
                  off_sector=u32(d, s + 0x70), off_geom=u32(d, s + 0x74), off_mesh=u32(d, s + 0x80),
                  dq=u32(d, 0), pad_after_mats=pad)


def materials(d: bytes, L: Layout) -> list[tuple[int, int, int]]:
    """[(checksum, plantilla, tamano)]"""
    out = []
    o = L.mat_start + 16
    for _ in range(L.mat_count):
        chk = u32(d, o)
        tpl = u32(d, o + 8 + 104)
        size = u32(d, o + 8 + 104 + 8 + 28)
        out.append((chk, tpl, size))
        o += size
    return out


# ---------------------------------------------------------------- WT -> WoR
# Deducido comparando models/talent/skeleton.skin de WT con el de WoR (misma malla en los dos juegos) y
# escenas de zonas de ambos. Vertices, caras, bloques con pesos ("submesh cafe") y texturas son identicos;
# cambian la cabecera, los materiales de algunas plantillas y el bloque sMesh.

WT_SMESH = 112
WOR_SMESH = 144

# Plantillas cuyo numero de propiedades de pixel shader cambio en WoR: numero en WT -> indices de WT que se
# conservan. Nombres de las propiedades de WT: NXTools (templates/*.py); los de WoR se deducen de sus valores.
#   852105c8 Complex (11): fuera ancho/posicion de transicion (3, 4) y potencia/cantidad de borde (9, 10).
#   96a8d9b5 SkinShaderEnvMap (14): lo mismo (3, 4, 12, 13) -> 10, como en WoR.
#   6f3f03f3 HairShader (13): fuera Ambient Cutoff (6) -> 12, como en WoR.
#   9c2d3c81 (14) y 4ec03414 (11): mismos esquemas que 96a8d9b5 y Complex (valores de WoR comparados).
# Con las de WT el juego se cierra al cargar el personaje.
PS_REMAP = {0x852105C8: {11: (0, 1, 2, 5, 6, 7, 8)}, 0xACD09A98: {11: (0, 1, 2, 5, 6, 7, 8)},
            0x96A8D9B5: {14: (0, 1, 2, 5, 6, 7, 8, 9, 10, 11)},
            0x6F3F03F3: {13: (0, 1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12)},
            0x9C2D3C81: {14: (0, 1, 2, 5, 6, 7, 8, 9, 10, 11)},     # SkinShaderEnvMap_VertexColor, como 96a8d9b5
            0x4EC03414: {11: (0, 1, 2, 5, 6, 7, 8)},                # 2 props de VS; PS como Complex
            0xC6E2C13E: {15: (0, 1, 2, 3, 4, 5, 8, 9, 10, 11, 12)}, # Band Hero / GH5 (15 -> 11 en WoR)
            0x628704FE: {15: (0, 1, 2, 3, 4, 5, 8, 9, 10, 11, 12)}}

# Plantillas exclusivas de Band Hero / GH5 inexistentes en WoR -> se reconstruyen como Complex (0x852105c8, 336 B).
UNKNOWN_BH_SHADERS = {0xE577E1E5, 0xD5463DE7, 0x15DAE507}
_COMPLEX_MAT_336 = bytes.fromhex(
    "1a858a2a7a9c1d21" + "00" * 104
    + "852105c80000000000000000000000d000000007000000d00000000300000140"
    + "0000000000000150000000000000000500000000000000020000000300000000"
    + "0000000000000150000200000000000000000000000000000000000000000000"
    + "3f8000003f8000003f8000003f4ccccd3f8000003f8000003f8000003f800000"
    + "3f8000003f8000003f8000003f8000003f800000000000000000000000000000"
    + "42c800000000000000000000000000000000000000000000000000003f800000"
    + "0000000000000000000000003f8000000c9279939ef9cfc0dec273cb00000000"
)


# Plantillas a las que WoR anadio propiedades de vertex shader: numero en WT -> las que faltan al final.
#   f76185ad (imagen animada por cuadros, con color por vertice): la matriz de UV. Sin ella las UV valen 0 y salen
#   franjas (publico del menu de WT). Valores de Z_RiotHouse y Z_EpicStage.
VS_ADD = {0xF76185AD: {4: ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0))}}

# Plantillas de Smash Hits que WoR no tiene (sus mallas no se dibujan) -> la equivalente.
#   f7541074: textura x mapa de luces, con el mapa en el juego de UV 2 y un color de mas que siempre es blanco. Es
#   e0ab9772, que lo lee del juego "lightmap 1". Comparten los mismos mapas de luces.
TPL_ALIAS = {0xF7541074: 0xE0AB9772}
PS_REMAP[0xF7541074] = {2: (0,)}


def _flags_alias(tpl: int, f: int) -> int:
    """Flags del sMesh (ya de WoR) de una malla cuya plantilla esta en TPL_ALIAS: el juego de UV 2 pasa a lightmap 1."""
    if tpl == 0xF7541074 and f & (1 << 18) and not f & (1 << 26):
        return f & ~(1 << 18) | 1 << 26
    return f


def _wor_flags(f: int) -> int:
    """WT marca los juegos de UV/lightmap con el bit 'sin comprimir' (17,19,..,27); WoR, con el bit de debajo
    (16,18,..,26). Los datos de vertice son los mismos."""
    out = f & ~0x0FFF0000
    for b in range(17, 28, 2):
        if f & (3 << (b - 1)):
            out |= 1 << (b - 1)
    return out


def _wor_material(m: bytes) -> bytes:
    tpl = u32(m, 0x70)
    vs_n, vs_o, ps_n, ps_o, tx_n, tx_o = struct.unpack_from(">6I", m, 0x78)
    if tpl in UNKNOWN_BH_SHADERS:
        tkeys = struct.unpack_from(f">{tx_n}I", m, tx_o) if 0 < tx_n <= 16 and tx_o + 4 * tx_n <= len(m) else ()
        t0 = tkeys[0] if len(tkeys) >= 1 else 0
        t1 = tkeys[1] if len(tkeys) >= 2 else t0
        t2 = tkeys[2] if len(tkeys) >= 3 else t0
        out = bytearray(_COMPLEX_MAT_336)
        out[0:8] = m[0:8]
        struct.pack_into(">3I", out, 0x140, t0, t1, t2)
        return bytes(out)
    add = VS_ADD.get(tpl, {}).get(vs_n)
    if add and ps_o == vs_o + 16 * vs_n:
        extra = b"".join(struct.pack(">4f", *v) for v in add)
        size, out = len(m), bytearray(m[:ps_o] + extra + m[ps_o:])
        struct.pack_into(">6I", out, 0x78, vs_n + len(add), vs_o, ps_n, ps_o + len(extra), tx_n, tx_o + len(extra))
        for x in range(0x90, 0xC0, 4):
            if u32(out, x) == size:
                struct.pack_into(">I", out, x, len(out))
        return bytes(out)
    keep = PS_REMAP.get(tpl, {}).get(ps_n)
    if keep is None or tx_o != ps_o + 16 * ps_n:
        return m
    size = len(m)
    props = b"".join(m[ps_o + 16 * i: ps_o + 16 * i + 16] for i in keep)
    out = bytearray(m[:ps_o]) + props + m[tx_o:]
    nsize = len(out)
    struct.pack_into(">6I", out, 0x78, vs_n, vs_o, len(keep), ps_o, tx_n, ps_o + len(props))
    for x in range(0x90, 0xC0, 4):      # tamano del material y fin de propiedades (repetido)
        if u32(out, x) == size:
            struct.pack_into(">I", out, x, nsize)
    return bytes(out)


def _wor_materials(wt: bytes, L: Layout) -> bytes:
    o = L.mat_start + 16
    mats = []
    for _c, _t, sz in materials(wt, L):
        m = bytearray(_wor_material(wt[o:o + sz]))
        if _t in TPL_ALIAS:
            struct.pack_into(">I", m, 0x70, TPL_ALIAS[_t])
        mats.append(bytes(m))
        o += sz
    body = b"".join(mats)
    head = bytearray(wt[L.mat_start:L.mat_start + 16])
    struct.pack_into(">I", head, 4, 16 + len(body))
    return bytes(head) + body


def _smesh_de_ghsh(m: bytes) -> bytes:
    """Smash Hits: escena de WT con la ficha de malla de 144 bytes (los mismos datos, en otro sitio) -> ficha de WT."""
    out = bytearray(WT_SMESH)
    U = lambda x: struct.unpack_from(">I", m, x)[0]
    out[0:16] = m[0:16]
    struct.pack_into(">I", out, 0x10, U(0x10))          # vertices
    struct.pack_into(">I", out, 0x24, U(0x24))          # flags
    out[0x2B] = m[0x2B]                                 # stride
    struct.pack_into(">I", out, 0x2C, U(0x44))
    struct.pack_into(">I", out, 0x34, U(0x4C))          # material
    out[0x44:0x48] = m[0x5C:0x60]                       # caras, vertices
    struct.pack_into(">I", out, 0x50, U(0x68))
    struct.pack_into(">II", out, 0x58, U(0x2C), U(0x7C))    # caras, bloque con pesos
    struct.pack_into(">I", out, 0x64, U(0x84))
    return bytes(out)


def _smesh_gh5_to_wor(m: bytes) -> bytes:
    """Permuta un sMesh de 144 bytes de GH5 / Band Hero al layout exacto de Warriors of Rock."""
    U = lambda x: struct.unpack_from(">I", m, x)[0]
    if U(0x14) != 0xFFFFFFFF:
        return m
    out = bytearray(WOR_SMESH)
    out[0:16] = m[0:16]                                 # esfera
    uv_off = U(0x10)
    uv_bytes = U(0x1C)
    packed_cnt = U(0x60)
    idx_cnt = (packed_cnt >> 16) & 0xFFFF
    vert_cnt = packed_cnt & 0xFFFF
    uv_stride = (uv_bytes // vert_cnt) if vert_cnt else 4
    bone_cnt = U(0x7C)
    cafe_off = U(0x74)
    extra_flag = U(0x6C)

    struct.pack_into(">IBBH", out, 0x18, uv_off, uv_stride, 0, vert_cnt)
    struct.pack_into(">I", out, 0x24, _wor_flags(U(0x24)))
    struct.pack_into(">II", out, 0x28, 0x111, 0x00FFEDBE)
    struct.pack_into(">IIII", out, 0x30, U(0x30), 0xFFFFFFFF, 0xFFFFFFFF, idx_cnt * 2)
    struct.pack_into(">I", out, 0x44, 0x102)
    out[0x48:0x4C] = m[0x48:0x4C]
    struct.pack_into(">IIIII", out, 0x50, U(0x50), 0xFFFFFFFF, 0xFFFFFFFF, 0, 0)
    struct.pack_into(">II", out, 0x64, bone_cnt, cafe_off)
    struct.pack_into(">HH", out, 0x7A, idx_cnt, vert_cnt)
    out[0x82] = 0xFF
    out[0x84] = (extra_flag >> 8) & 0xFF
    out[0x85] = (extra_flag >> 16) & 0xFF
    return bytes(out)


def remap_extra_bones(data: bytes, max_bone: int = 92) -> bytes:
    """Remapea huesos de fisica/cabello (> max_bone) al hueso padre valido o Bone_Head/Chest/Pelvis."""
    if detect(data) != "wor":
        return data
    L = layout(data)
    out = bytearray(data)
    base = L.scene + L.off_mesh
    for i in range(L.mesh_count):
        sm = base + i * WOR_SMESH
        sy = struct.unpack_from(">f", out, sm + 4)[0]
        _, co = struct.unpack_from(">II", out, sm + 0x64)
        if co in (0, 0xFFFFFFFF):
            continue
        p = L.scene + co
        if p + 32 > len(out) or out[p : p + 4] != b"\xca\xfe\xba\xb4":
            continue
        fallback = 6 if sy >= 1.35 else (4 if sy >= 0.90 else 1)
        cur = p + 32
        top = 0
        while cur + 16 <= len(out) and out[cur + 12 : cur + 16] == b"\xfa\xce\xf0\x00":
            nv1 = struct.unpack_from(">I", out, cur)[0]
            nv2 = struct.unpack_from(">I", out, cur + 8)[0]
            if nv1 != nv2 or nv1 == 0 or nv1 > 10000:
                break
            bones = list(out[cur + 4 : cur + 8])
            if any(b > max_bone for b in bones):
                rep = next((b for b in bones if 0 < b <= max_bone), fallback)
                for k in range(4):
                    if bones[k] > max_bone:
                        bones[k] = rep
                        out[cur + 4 + k] = rep
            top = max(top, max(bones))
            cur += 16 + nv1 * 32
        out[sm + 0x84] = top
    return bytes(out)


def gh5_to_wor(data: bytes, remap_bones: bool = True) -> bytes:
    """Convierte una escena .skin.xen de GH5 / Band Hero al formato completo de Warriors of Rock.
    remap_bones: lleva los huesos > 92 a uno del esqueleto generico de WoR. Solo con el esqueleto generico: con el
    del propio personaje (GH_Rocker_<X>.ske) esos indices (dedos, ropa) son validos y remapearlos deforma las manos."""
    if detect(data) != "wor":
        return data
    L = layout(data)
    head = bytearray(data[:128])
    new_mats = _wor_materials(data, L)
    prefix = bytearray(head + new_mats)
    prefix += bytes((-len(prefix)) % 128)
    new_scene = len(prefix)
    delta_scene = new_scene - L.scene
    rest = bytearray(data[L.scene:])
    for i in range(L.mesh_count):
        off = L.off_mesh + i * WOR_SMESH
        rest[off : off + WOR_SMESH] = _smesh_gh5_to_wor(bytes(rest[off : off + WOR_SMESH]))
    old_footer = u32(rest, 0x3C)
    struct.pack_into(">I", rest, 0x3C, old_footer + delta_scene)
    if L.dq not in (0, 0xFFFFFFFF):
        struct.pack_into(">I", prefix, 0, L.dq + delta_scene)
    out = reduce_uv_sets(bytes(prefix + rest))
    # sin remapear se llama igual con tope 255: es la que escribe en cada sMesh (+0x84) el hueso mas alto usado
    return remap_extra_bones(out, max_bone=92 if remap_bones else 255)


def _smeshes(wt: bytes, L: Layout) -> tuple[list[bytes], int]:
    """(fichas de malla con la disposicion de WT, tamano de cada una en el archivo)"""
    o, n = L.scene + L.off_mesh, L.mesh_count
    if n and u32(wt, L.scene + 0x8C) == L.off_mesh + n * WOR_SMESH:         # 0x8C: donde acaban las fichas
        return [_smesh_de_ghsh(wt[o + i * WOR_SMESH:o + (i + 1) * WOR_SMESH]) for i in range(n)], WOR_SMESH
    return [wt[o + i * WT_SMESH:o + (i + 1) * WT_SMESH] for i in range(n)], WT_SMESH


def _wor_smesh(wt: bytes, o: int, delta: int) -> bytes:
    def U(x):
        return struct.unpack_from(">I", wt, o + x)[0]

    def H(x):
        return struct.unpack_from(">H", wt, o + x)[0]

    sub = struct.unpack_from(">i", wt, o + 0x5C)[0]
    faces, verts = H(0x44), H(0x46)
    unk = U(0x50)
    m = bytearray(WOR_SMESH)
    m[0:16] = wt[o:o + 16]                                    # esfera
    # flujo de vertices: las mallas estaticas lo llevan en 0x10; las de pesos (posicion en el bloque cafe)
    # llevan ahi ceros y el flujo de UV/color en 0x18
    struct.pack_into(">IBBH", m, 0x18 if sub >= 0 else 0x10, U(0x10) + delta, wt[o + 0x2B], 0, verts)
    struct.pack_into(">I", m, 0x24, _wor_flags(U(0x24)))
    if sub >= 0:
        struct.pack_into(">II", m, 0x28, 0x111, 0x00FFEDBE)
    struct.pack_into(">IIII", m, 0x30, U(0x58) + delta, 0xFFFFFFFF, 0xFFFFFFFF, faces * 2)
    struct.pack_into(">I", m, 0x44, 0x102)
    m[0x48:0x4C] = wt[o + 0x2C:o + 0x30]
    struct.pack_into(">IIIII", m, 0x50, U(0x34), 0xFFFFFFFF, 0xFFFFFFFF, 0, 0)    # material
    struct.pack_into(">Ii", m, 0x64, U(0x64), sub + delta if sub >= 0 else -1)
    struct.pack_into(">HH", m, 0x7A, faces, verts)
    m[0x82] = 0xFF
    # WT 00 AA BB 00 -> WoR BB AA 00 00 (huesos / variante de shader)
    m[0x84], m[0x85] = (unk >> 8) & 0xFF, (unk >> 16) & 0xFF
    return bytes(m)


# ---------------------------------------------------------------- vertices de mallas estaticas
# Flags del sMesh (NXTools constants.py): bit 16/17 juego UV 1 (comprimido / sin comprimir), 18/19 juego 2,
# 20/21 juego 3, 22/23 juego 4, 24/25 lightmap 2, 26/27 lightmap 1, 4 color, 8 valor antes del color,
# 10/11 una/dos tangentes, 12 pivote de cartel, 14 valor tras el color.
# GHWT marca sus mallas como "sin comprimir" pero los datos van comprimidos (normal empaquetada en un u32, UV
# en half); WoR hace caso a los flags (por eso _wor_flags baja los bits). Los customs de GHWT:DE exportados con
# NXTools si guardan floats (normal y tangentes vec3f, UV float): WoR los leeria como comprimidos (negro).
_UV_PAIRS = ((16, 17), (18, 19), (20, 21), (22, 23), (26, 27), (24, 25))


def _vertex_parts(flags: int, compressed: bool) -> list[tuple[str, int]]:
    norm = 4 if compressed else 12
    uv = 4 if compressed else 8
    parts = [("pos", 12)]
    if flags & (1 << 12):
        parts.append(("raw", 12))
    parts.append(("normal", norm))
    tangents = 2 if flags & (1 << 11) else 1 if flags & (1 << 10) else 0
    parts += [("normal", norm)] * tangents
    if flags & (1 << 8):
        parts.append(("raw", 4))
    if flags & (1 << 4):
        parts.append(("raw", 4))
    if flags & (1 << 14):
        parts.append(("raw", 4))
    for lo, hi in _UV_PAIRS:
        if flags & ((1 << lo) | (1 << hi)):
            parts.append(("uv", uv))
    return parts


def _pack_normal(x: float, y: float, z: float) -> int:
    c = lambda v: max(-1.0, min(1.0, v))
    return (int(c(x) * 1023.0) & 0x7FF) | ((int(c(y) * 1023.0) & 0x7FF) << 11) | ((int(c(z) * 511.0) & 0x3FF) << 22)


def _compress_vertices(buf: bytearray, start: int, count: int, flags: int) -> int:
    """Reescribe en su sitio `count` vertices sin comprimir (floats) en el formato comprimido. Devuelve el
    stride nuevo."""
    src = _vertex_parts(flags, False)
    dst = _vertex_parts(flags, True)
    s_stride = sum(n for _, n in src)
    d_stride = sum(n for _, n in dst)
    out = bytearray()
    for v in range(count):
        o = start + v * s_stride
        for (kind, n), _ in zip(src, dst):
            if kind == "normal":
                out += struct.pack(">I", _pack_normal(*struct.unpack_from(">3f", buf, o)))
            elif kind == "uv":
                u, w = struct.unpack_from(">2f", buf, o)
                out += struct.pack(">2e", max(-65504.0, min(65504.0, u)), max(-65504.0, min(65504.0, w)))
            else:
                out += buf[o:o + n]
            o += n
    buf[start:start + len(out)] = out
    return d_stride


SECTOR_SIZE = 96   # 0, nombre, flags, lightgroup, 48 de relleno, esfera, 16
CGEOM_SIZE = 96    # tamano, 8, 256, caja (32), 24, primera malla (+72), numero de mallas (+76), 16


def sector_meshes(d: bytes) -> dict[int, list[int]]:
    """{clave del sector: [indices de sMesh]} (los sectores con el flag 0x20 no tienen geometria)."""
    L = layout(d)
    S = L.scene
    out = {}
    go = S + L.off_geom
    for i in range(L.sector_count):
        so = S + L.off_sector + i * SECTOR_SIZE
        name, flags = u32(d, so + 4), u32(d, so + 8)
        if flags & 0x20:
            continue
        start, cnt = u32(d, go + 72), struct.unpack_from(">i", d, go + 76)[0]
        go += CGEOM_SIZE
        out[name] = list(range(start, start + max(cnt, 0)))
    return out


def sectors_using_templates(d: bytes, mat_tpl: dict[int, int], templates: set[int]) -> set[int]:
    """Claves de los sectores con alguna malla cuyo material (buscado en mat_tpl: checksum -> plantilla, de
    todas las escenas del pak) usa una de esas plantillas."""
    if detect(d) != "wor" or not templates:
        return set()
    L = layout(d)
    S = L.scene
    out = set()
    for name, meshes in sector_meshes(d).items():
        if any(mat_tpl.get(u32(d, S + L.off_mesh + m * WOR_SMESH + 0x50)) in templates for m in meshes):
            out.add(name)
    return out


SHRINK = 0.001
BILLBOARD_DROP = 10000.0


def blank_sectors(d: bytes, keys: set[int]) -> tuple[bytes, int]:
    """Escena de WoR con las mallas de esos sectores encogidas a SHRINK de su tamano alrededor de su centro (no
    se ven). Nada de triangulos de area 0: con indices a 0 o vertices colapsados la carga de la zona se cuelga. Las mallas con pesos (flujo en 0x18) no se tocan. Devuelve (datos, mallas tocadas)."""
    if detect(d) != "wor" or not keys:
        return d, 0
    L = layout(d)
    S = L.scene
    out = bytearray(d)
    n = 0
    for name, meshes in sector_meshes(d).items():
        if name not in keys:
            continue
        for m in meshes:
            mo = S + L.off_mesh + m * WOR_SMESH
            off, stride, _, cnt = struct.unpack_from(">IBBH", d, mo + 0x10)
            vb = S + off + 32                      # los vertices van tras una cabecera de 32 bytes
            if not off or not cnt or stride < 12 or vb + cnt * stride > len(out):
                continue
            if u32(d, mo + 0x24) & 0x1000 and stride >= 24:
                # malla de cartel (bit 12): tras la posicion va el pivote, y el tamano lo pone el sombreador
                # (los destellos de WT miden casi 0 en vertices y salen como rectangulos gigantes). Encogerla no
                # sirve: se baja entera (posicion y pivote) BILLBOARD_DROP metros, fuera de cualquier camara.
                for v in range(cnt):
                    for at in (vb + v * stride, vb + v * stride + 12):
                        x, y, z = struct.unpack_from(">3f", out, at)
                        struct.pack_into(">3f", out, at, x, y - BILLBOARD_DROP, z)
                n += 1
                continue
            pts = [struct.unpack_from(">3f", out, vb + v * stride) for v in range(cnt)]
            c = [sum(p[a] for p in pts) / cnt for a in range(3)]
            for v, p in enumerate(pts):
                struct.pack_into(">3f", out, vb + v * stride, *(c[a] + (p[a] - c[a]) * SHRINK for a in range(3)))
            n += 1
    return bytes(out), n


def wt_to_wor(wt: bytes) -> bytes:
    """Convierte una escena .scn/.skin/.mdl de WT (X360) al formato de WoR."""
    if detect(wt) != "wt":
        raise ValueError("no es una escena de WT")
    L = layout(wt)
    S = L.scene
    rel = lambda x: u32(wt, S + x)
    n = L.mesh_count
    footer = rel(0x3C)                      # = disqualifiers / fin de datos, relativo a 32
    data_end = 32 + footer
    meshes, size = _smeshes(wt, L)
    mesh_end = L.off_mesh + n * size        # relativo a S
    grow = n * (WOR_SMESH - size)
    delta = (grow + 127) & ~127             # conserva la alineacion de UV, caras y bloques cafe

    out = bytearray(wt[0:32])
    out += bytes(128 - 32)
    out += _wor_materials(wt, L)
    out += bytes((-len(out)) % 128)
    S2 = len(out)

    sc = bytearray(wt[S:S + L.off_mesh])
    tpl = {c: t for c, t, _ in materials(wt, L)}
    for m in meshes:
        w = bytearray(_wor_smesh(m, 0, delta))
        struct.pack_into(">I", w, 0x24, _flags_alias(tpl.get(u32(w, 0x50), 0), u32(w, 0x24)))
        sc += w
    sc += b"\xEA" * (delta - grow)
    sc += wt[S + mesh_end:data_end]
    # vertices de verdad sin comprimir (customs de NXTools) -> formato comprimido que WoR espera con esos flags
    done = {}
    for i, m in enumerate(meshes):
        if struct.unpack_from(">i", m, 0x5C)[0] >= 0:
            continue                          # con pesos: van en el bloque cafe
        flags, stride, verts = u32(m, 0x24), m[0x2B], struct.unpack_from(">H", m, 0x46)[0]
        raw = sum(x for _, x in _vertex_parts(flags, False))
        packed = sum(x for _, x in _vertex_parts(flags, True))
        if stride != raw or raw == packed or not verts:
            continue
        vb = u32(m, 0x10) + delta + 32
        if vb not in done:
            if vb + verts * raw > len(sc):
                continue
            done[vb] = _compress_vertices(sc, vb, verts, flags)
        sc[L.off_mesh + i * WOR_SMESH + 0x14] = done[vb]
    for x in (0x48, 0x50, 0x8C):            # indices de malla, relleno FF, relleno EA
        if rel(x) >= mesh_end:
            struct.pack_into(">I", sc, x, rel(x) + delta)
    struct.pack_into(">I", sc, 0x64, 0)
    struct.pack_into(">I", sc, 0x78, 0xFFFFFFFF)   # sin QTRE (como las .skin de WoR)
    out += sc
    new_footer = len(out) - 128
    struct.pack_into(">I", out, S2 + 0x3C, new_footer)
    if L.dq not in (0, 0xFFFFFFFF):
        struct.pack_into(">I", out, 0, new_footer)
    out += wt[data_end:]
    return remap_extra_bones(fix_bounds(reduce_uv_sets(pc_weighted_to_x360(bytes(out)))))


def fix_bounds(d: bytes) -> bytes:
    """Esfera envolvente de la escena (CScene +0x20: centro xyz y radio). NXTools la deja con radio 0 y el
    motor descarta el modelo entero (personaje invisible). Se calcula con la caja (CScene +0x00: min, +0x10:
    max), como la de WoR."""
    if detect(d) != "wor":
        return d
    L = layout(d)
    S = L.scene
    cx, cy, cz, r = struct.unpack_from(">4f", d, S + 0x20)
    if r > 0:
        return d
    lo = struct.unpack_from(">3f", d, S)
    hi = struct.unpack_from(">3f", d, S + 0x10)
    c = [(a + b) / 2 for a, b in zip(lo, hi)]
    r = sum(((b - a) / 2) ** 2 for a, b in zip(lo, hi)) ** 0.5
    out = bytearray(d)
    struct.pack_into(">4f", out, S + 0x20, *c, r)
    return bytes(out)


# ---------------------------------------------------------------- mallas con pesos exportadas para PC
# Los customs de GHWT:DE (exportados con NXTools, formato de GHWT de PC) guardan las mallas con pesos asi:
#   flujo de UV/color: UV en float (8 bytes por juego); WoR los quiere en half (4 bytes).
#   bloque cafe: vertices de 56 bytes = 14 floats (x, nx, bx, tx, y, ny, by, ty, z, nz, bz, tz, w0, w1);
#     WoR (X360): 32 bytes = posicion 3f, u16 w1, u16 w0, normal, tangente y bitangente empaquetadas (11/11/10)
#     y BAAD F00D. El bitangente de PC va con el signo cambiado (NXTools escribe -bitan).
#   bloques sin alinear (hasta direcciones impares); los de WoR van a 32 (UV), 16 (caras) y 4096 (cafe).
#   sMesh 0x84: el hueso mas alto que usa la malla. NXTools pone el mismo en todas; si una usa uno mayor,
#     el motor sale del array de matrices y el juego se cierra.
# Comprobado con mallas de cas_pieces de WoR (pesos 1 hueso = 0000/ffff, 2 huesos suman ffff, etc.).
PC_CAFE_VERTEX = 56
X360_CAFE_VERTEX = 32


def _uv_layout(flags: int) -> tuple[int, int]:
    """(bytes de color, juegos de UV) del flujo de UV de una malla con pesos."""
    sets = sum(1 for lo, hi in _UV_PAIRS if flags & ((1 << lo) | (1 << hi)))
    return (4 if flags & (1 << 4) else 0), sets


def _cafe_size(d: bytes, c: int, vsize: int) -> int | None:
    if d[c:c + 16] != b"\xCA\xFE\xBA\xB4" * 4:
        return None
    n = sum(struct.unpack_from(">3I", d, c + 20))
    p = c + 32
    for _ in range(n):
        if p + 16 > len(d) or u32(d, p + 12) != 0xFACEF000:
            return None
        p += 16 + u32(d, p) * vsize
    return p - c


def _cafe_pc_to_x360(d: bytes, c: int) -> tuple[bytes, int]:
    """Bloque cafe de PC -> X360. Devuelve (bloque, hueso mas alto)."""
    out = bytearray(d[c:c + 32])
    n = sum(struct.unpack_from(">3I", d, c + 20))
    p = c + 32
    top = 0
    for _ in range(n):
        cnt = u32(d, p)
        top = max(top, max(d[p + 4:p + 8]))
        out += d[p:p + 16]
        p += 16
        for _v in range(cnt):
            x, nx, bx, tx, y, ny, by, ty, z, nz, bz, tz, w0, w1 = struct.unpack_from(">14f", d, p)
            q = lambda w: max(0, min(0xFFFF, int(round(w * 0xFFFF))))
            out += struct.pack(">3fHHIIIHH", x, y, z, q(w1), q(w0), _pack_normal(nx, ny, nz),
                               _pack_normal(tx, ty, tz), _pack_normal(-bx, -by, -bz), 0xBAAD, 0xF00D)
            p += PC_CAFE_VERTEX
    return bytes(out), top


def _uv_float_to_half(d: bytes, start: int, count: int, color: int, sets: int, keep: int | None = None) -> bytes:
    out = bytearray()
    stride = color + 8 * sets
    keep = sets if keep is None else keep
    lim = lambda v: max(-65504.0, min(65504.0, v))
    for v in range(count):
        o = start + v * stride
        out += d[o:o + color]
        for s in range(keep):
            a, b = struct.unpack_from(">2f", d, o + color + 8 * s)
            out += struct.pack(">2e", lim(a), lim(b))
    return bytes(out)


MAX_UV_SETS = 2   # las mallas de personaje de WoR (cas_pieces) llevan 1 o 2 juegos de UV; con 3 o 4 el juego se cierra


def _uv_sets_to_keep(d: bytes, start: int, count: int, color: int, sets: int) -> int:
    """Juegos de UV que se conservan: 1 si todos son iguales al primero (GHWT:DE repite el mismo), si no
    hasta MAX_UV_SETS."""
    if sets <= 1:
        return sets
    stride = color + 8 * sets
    for v in range(count):
        o = start + v * stride + color
        if any(d[o + 8 * s:o + 8 * s + 8] != d[o:o + 8] for s in range(1, sets)):
            return min(sets, MAX_UV_SETS)
    return 1


def _uv_flags(flags: int, keep: int) -> int:
    """Quita de las flags de la malla los juegos de UV que no se conservan (los ultimos)."""
    present = [(lo, hi) for lo, hi in _UV_PAIRS if flags & ((1 << lo) | (1 << hi))]
    for lo, hi in present[keep:]:
        flags &= ~((1 << lo) | (1 << hi))
    return flags


def pc_weighted_to_x360(d: bytes) -> bytes:
    """Escena de WoR (salida de wt_to_wor) cuyas mallas con pesos vienen en el formato de PC -> X360, con los
    bloques realineados. Si alguna malla no encaja con el formato de PC, la devuelve sin tocar."""
    if detect(d) != "wor":
        return d
    L = layout(d)
    S = L.scene
    meshes = []
    for i in range(L.mesh_count):
        o = S + L.off_mesh + i * WOR_SMESH
        sub = struct.unpack_from(">i", d, o + 0x68)[0]
        vs, stride, _b, verts = struct.unpack_from(">IBBH", d, o + 0x18)
        idx, faces = u32(d, o + 0x30), struct.unpack_from(">H", d, o + 0x7A)[0]
        color, sets = _uv_layout(u32(d, o + 0x24))
        if sub < 0 or stride != color + 8 * sets or not verts:
            return d
        if _cafe_size(d, S + sub, PC_CAFE_VERTEX) is None:
            return d
        meshes.append((o, vs, verts, idx, faces, sub, color, sets))
    if not meshes:
        return d
    footer = u32(d, S + 0x3C)
    data_end = 128 + footer
    start = min(min(m[1], m[3], m[5]) for m in meshes)
    end = max(m[5] + _cafe_size(d, S + m[5], PC_CAFE_VERTEX) for m in meshes)
    for x in (0x48, 0x50, 0x8C):
        if start <= u32(d, S + x) < end:
            return d                        # algo de la escena apunta dentro de los bloques: no se mueve
    out = bytearray(d[:S + start])

    def align(a):
        out.extend(b"\0" * ((-(len(out) - S)) % a))
        return len(out) - S

    for o, vs, verts, idx, faces, sub, color, sets in meshes:
        so = o - S
        nvs = align(32)
        keep = _uv_sets_to_keep(d, S + vs + 32, verts, color, sets)
        out += d[S + vs:S + vs + 32] + _uv_float_to_half(d, S + vs + 32, verts, color, sets, keep)
        nidx = align(16)
        out += d[S + idx:S + idx + 32 + faces * 2]
        nsub = align(4096)
        cafe, top = _cafe_pc_to_x360(d, S + sub)
        out += cafe
        struct.pack_into(">IB", out, S + so + 0x18, nvs, color + 4 * keep)
        struct.pack_into(">I", out, S + so + 0x24, _uv_flags(u32(d, o + 0x24), keep))
        struct.pack_into(">I", out, S + so + 0x30, nidx)
        struct.pack_into(">i", out, S + so + 0x68, nsub)
        out[S + so + 0x84] = top
    align(128)
    out += d[S + end:data_end]
    new_footer = len(out) - 128
    struct.pack_into(">I", out, S + 0x3C, new_footer)
    if u32(d, 0) not in (0, 0xFFFFFFFF):
        struct.pack_into(">I", out, 0, new_footer)
    out += d[data_end:]
    return bytes(out)


def reduce_uv_sets(d: bytes) -> bytes:
    """Mallas con pesos (X360, UV en half) con mas de MAX_UV_SETS juegos de UV: se compactan en su sitio (el
    bloque conserva su tamano; lo que sobra queda a cero) y se corrigen paso y flags. Las de PC ya salen
    reducidas de pc_weighted_to_x360."""
    if detect(d) != "wor":
        return d
    L = layout(d)
    S = L.scene
    out = bytearray(d)
    for i in range(L.mesh_count):
        o = S + L.off_mesh + i * WOR_SMESH
        if struct.unpack_from(">i", d, o + 0x68)[0] < 0:
            continue
        vs, stride, _b, verts = struct.unpack_from(">IBBH", d, o + 0x18)
        flags = u32(d, o + 0x24)
        color, sets = _uv_layout(flags)
        if sets <= MAX_UV_SETS or stride != color + 4 * sets or not verts:
            continue
        base = S + vs + 32
        same = all(d[base + v * stride + color + 4 * k: base + v * stride + color + 4 * k + 4] ==
                   d[base + v * stride + color: base + v * stride + color + 4]
                   for v in range(verts) for k in range(1, sets))
        keep = 1 if same else MAX_UV_SETS
        ns = color + 4 * keep
        blk = bytearray(verts * stride)
        for v in range(verts):
            blk[v * ns:(v + 1) * ns] = d[base + v * stride: base + v * stride + ns]
        out[base:base + verts * stride] = blk
        out[o + 0x1C] = ns
        struct.pack_into(">I", out, o + 0x24, _uv_flags(flags, keep))
    return bytes(out)


# ---------------------------------------------------------------- fusion de escenas
# Los customs de GHWT:DE pueden traer el personaje en varias mallas (Mesh= varias veces: cabeza y cuerpo).
# WoR dibuja un solo archivo por cuerpo completo (CAS_Full_Body mesh), asi que se juntan en una escena.
# CScene de las .skin de WoR (offsets relativos a su inicio):
#   +0x00 caja (min, max), +0x20 esfera, +0x3C fin de datos (relativo a 128; tambien en el campo 0 del archivo),
#   +0x48 indices de malla (u32 0..n-1), +0x4C numero de mallas, +0x50 bloque FF/AA (16 bytes),
#   +0x6C sectores, +0x70 sectores, +0x74 CGeom, +0x7C n x 32 bytes a cero, +0x80 sMesh, +0x8C n x 0xEAEAEAEA.
# Cada sMesh apunta a sus bloques (UV +0x18, vertices +0x10, caras +0x30, bloque con pesos +0x68); los
# bloques no llevan offsets dentro, asi que se mueven enteros.
MESH_PTRS = (0x10, 0x18, 0x30, 0x68)
DATA_ALIGN = 0x1000


def _data_range(d: bytes, L: Layout) -> tuple[int, int]:
    S = L.scene
    ptrs = [u32(d, S + L.off_mesh + i * WOR_SMESH + p) for i in range(L.mesh_count) for p in MESH_PTRS]
    start = min(p for p in ptrs if p not in (0, 0xFFFFFFFF))
    return start, 128 + u32(d, S + 0x3C) - S


def merge_scenes(a: bytes, b: bytes) -> bytes:
    """Escena de WoR con las mallas de a y de b (b se anade al ultimo CGeom de a). Las dos usan el mismo
    esqueleto. Materiales con la misma clave se guardan una vez."""
    if detect(a) != "wor" or detect(b) != "wor":
        raise ValueError("merge_scenes: las dos escenas deben estar en formato de WoR")
    La, Lb = layout(a), layout(b)
    Sa, Sb = La.scene, Lb.scene
    na, nb = La.mesh_count, Lb.mesh_count
    n = na + nb
    # materiales
    mats = bytearray()
    seen = set()
    count = 0
    for d, L in ((a, La), (b, Lb)):
        o = L.mat_start + 16
        for chk, _tpl, size in materials(d, L):
            if chk not in seen:
                seen.add(chk)
                mats += d[o:o + size]
                count += 1
            o += size
    out = bytearray(a[:128])
    mh = bytearray(a[La.mat_start:La.mat_start + 16])
    struct.pack_into(">HI", mh, 2, count, 16 + len(mats))
    out += mh + mats
    out += bytes((-len(out)) % 128)
    S = len(out)
    # cabecera de la escena
    geoms_end = La.off_geom + La.sector_count * CGEOM_SIZE   # un CGeom por sector con geometria (como mucho)
    zero_tbl = u32(a, Sa + 0x7C)
    sc = bytearray(a[Sa:Sa + zero_tbl])
    off_mesh = zero_tbl + 32 * n
    sc += bytes(32 * n)
    meshes = [bytearray(a[Sa + La.off_mesh + i * WOR_SMESH:][:WOR_SMESH]) for i in range(na)]
    meshes += [bytearray(b[Sb + Lb.off_mesh + i * WOR_SMESH:][:WOR_SMESH]) for i in range(nb)]
    mesh_at = len(sc)
    sc += bytes(WOR_SMESH * n)
    ea = len(sc)
    sc += b"\xEA" * (4 * n)
    idx = len(sc)
    sc += b"".join(struct.pack(">I", i) for i in range(n))
    ff = len(sc)
    sc += b"\xFF" * 8 + b"\xAA" * 8
    # datos: cada bloque conserva su alineacion modulo DATA_ALIGN
    a0, a1 = _data_range(a, La)
    b0, b1 = _data_range(b, Lb)
    da = len(sc) + ((a0 - len(sc)) % DATA_ALIGN)
    sc += bytes(da - len(sc))
    sc += a[Sa + a0:Sa + a1]
    db = len(sc) + ((b0 - len(sc)) % DATA_ALIGN)
    sc += bytes(db - len(sc))
    sc += b[Sb + b0:Sb + b1]
    for i, m in enumerate(meshes):
        shift = (da - a0) if i < na else (db - b0)
        for p in MESH_PTRS:
            v = u32(m, p)
            if v not in (0, 0xFFFFFFFF):
                struct.pack_into(">I", m, p, v + shift)
        sc[mesh_at + i * WOR_SMESH:mesh_at + (i + 1) * WOR_SMESH] = m
    # campos de la escena
    struct.pack_into(">I", sc, 0x48, idx)
    struct.pack_into(">I", sc, 0x4C, n)
    struct.pack_into(">I", sc, 0x50, ff)
    struct.pack_into(">I", sc, 0x7C, zero_tbl)
    struct.pack_into(">I", sc, 0x80, off_mesh)
    struct.pack_into(">I", sc, 0x8C, ea)
    if off_mesh != mesh_at:
        raise AssertionError("merge_scenes: tabla de mallas fuera de sitio")
    # caja y esfera: union
    lo = [min(x, y) for x, y in zip(struct.unpack_from(">3f", a, Sa), struct.unpack_from(">3f", b, Sb))]
    hi = [max(x, y) for x, y in zip(struct.unpack_from(">3f", a, Sa + 16), struct.unpack_from(">3f", b, Sb + 16))]
    struct.pack_into(">3f", sc, 0, *lo)
    struct.pack_into(">3f", sc, 16, *hi)
    c = [(x + y) / 2 for x, y in zip(lo, hi)]
    r = sum(((y - x) / 2) ** 2 for x, y in zip(lo, hi)) ** 0.5
    struct.pack_into(">4f", sc, 0x20, *c, r)
    # ultimo CGeom con geometria: lleva tambien las mallas de b
    go = La.off_geom
    last = None
    for i in range(La.sector_count):
        so = La.off_sector + i * SECTOR_SIZE
        if u32(a, Sa + so + 8) & 0x20:
            continue
        last = (so, go)
        go += CGEOM_SIZE
    if last is None:
        raise ValueError("merge_scenes: la primera escena no tiene geometria")
    so, go = last
    start = u32(sc, go + 72)
    struct.pack_into(">i", sc, go + 76, n - start)
    gl = [min(x, y) for x, y in zip(struct.unpack_from(">3f", sc, go + 16), lo)]
    gh = [max(x, y) for x, y in zip(struct.unpack_from(">3f", sc, go + 32), hi)]
    struct.pack_into(">3f", sc, go + 16, *gl)
    struct.pack_into(">3f", sc, go + 32, *gh)
    struct.pack_into(">4f", sc, so + 0x40, *c, r)
    out += sc
    footer = len(out) - 128
    struct.pack_into(">I", out, S + 0x3C, footer)
    if La.dq not in (0, 0xFFFFFFFF):
        struct.pack_into(">I", out, 0, footer)
    out += a[128 + u32(a, Sa + 0x3C):]
    return bytes(out)
