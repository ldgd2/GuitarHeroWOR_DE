"""Texturas .tex de Neversoft: las de PC (GHWT:DE / NXTools) al formato de Xbox 360 que lee WoR.

Cabecera (big endian, igual en las dos):
    FACECAA7, u16 0x011C, u16 numero, u32 tabla, u32 fin de las cabeceras D3D, FFFFFFFF, u32, u32 28, relleno EF
Entrada (40 bytes):
    u16 0x0A28, u8 flags (PC 0x13, X360 0x02), u8 tipo (0 color, 1 normal, 3 especular, 4 cubo...),
    u32 clave, u16 ancho, alto, 1, ancho, alto, 1, u8 mipmaps, u8 bpp, u8 compresion (0 sin, 1 DXT1, 5 DXT5,
    6 DXN), u8 0, y luego:
        PC:   u32 0, u32 offset del DDS, u32 tamano del DDS, u32 0
        X360: u32 offset de los mipmaps, u32 offset de la cabecera D3D (52 bytes, con la constante de textura de
              Xenos en +28), u32 tamano, u32 offset del nivel 0
Los datos de X360 van "tiled" (bloques de 32x32 en el orden de la GPU) y con los bytes cambiados de 16 en 16
(DXT) o de 32 en 32 (8888). El juego pone las direcciones de la constante al cargar.

Comprobado con las .tex de cas_pieces de WoR: deshacer el tiled de una de ellas da la imagen bien
(tools/wtde2wor/gh_tex.py --check). Los mipmaps no se convierten (el juego solo usa el nivel 0; mipmax = 0).
"""
from __future__ import annotations

import struct

import numpy as np

MAGIC = 0xFACECAA7
ENTRY = 40
D3D_HEADER = 52
PAGE = 0x1000

# formatos de la constante de textura de Xenos
XE_8888, XE_DXT1, XE_DXT45, XE_DXN = 6, 18, 20, 49
# cabeceras D3D de WoR (de sus .tex) por formato: se cambian tamano, pitch y mipmaps
_D3D_2D = bytes.fromhex("00200003 00000001 00000000 00000000 00000000 ffff0000 ffff0000"
                        "80000002 00000052 00000000 00000d10 00000000 00000a00".replace(" ", ""))
_D3D_CUBE = bytes.fromhex("00200003 00000001 00000000 00000000 00000000 ffff0000 ffff0000"
                          "80800002 00000086 1407e03f 00000c14 00000140 00000e00".replace(" ", ""))


def _align(v: int, a: int) -> int:
    return (v + a - 1) // a * a


def tiled_index(x: np.ndarray, y: np.ndarray, width: int, log_bpb: int) -> np.ndarray:
    """Indice (en bloques) del bloque (x, y) en una superficie tiled de `width` bloques de ancho (XGAddress2DTiled)."""
    aw = _align(width, 32)
    macro = ((x >> 5) + (y >> 5) * (aw >> 5)) << (log_bpb + 7)
    micro = ((x & 7) + ((y & 0xE) << 2)) << log_bpb
    off = macro + ((micro & ~0xF) << 1) + (micro & 0xF) + ((y & 1) << 4)
    return (((off & ~0x1FF) << 3) + ((y & 16) << 7) + ((off & 0x1C0) << 2)
            + (((((y & 8) >> 2) + (x >> 3)) & 3) << 6) + (off & 0x3F)) >> log_bpb


def _surface(wb: int, hb: int, bpb: int) -> tuple[int, int, int]:
    """(ancho y alto alineados en bloques, bytes) de un nivel tiled."""
    aw, ah = _align(wb, 32), _align(hb, 32)
    return aw, ah, _align(aw * ah * bpb, PAGE)


def tile(linear: bytes, wb: int, hb: int, bpb: int) -> bytes:
    aw, ah, size = _surface(wb, hb, bpb)
    src = np.frombuffer(linear, dtype=np.uint8)[:wb * hb * bpb].reshape(hb, wb, bpb)
    y, x = np.mgrid[0:hb, 0:wb]
    idx = tiled_index(x.astype(np.int64), y.astype(np.int64), aw, bpb.bit_length() - 1)
    out = np.zeros((size // bpb, bpb), dtype=np.uint8)
    out[idx.ravel()] = src.reshape(-1, bpb)
    return out.tobytes()


def untile(tiled: bytes, wb: int, hb: int, bpb: int) -> bytes:
    aw, _ah, _size = _surface(wb, hb, bpb)
    src = np.frombuffer(tiled, dtype=np.uint8)
    src = src[:len(src) // bpb * bpb].reshape(-1, bpb)
    y, x = np.mgrid[0:hb, 0:wb]
    idx = tiled_index(x.astype(np.int64), y.astype(np.int64), aw, bpb.bit_length() - 1)
    return src[idx.ravel()].tobytes()


def swap16(b: bytes) -> bytes:
    a = np.frombuffer(b, dtype=np.uint8).copy()
    a = a[:len(a) // 2 * 2].reshape(-1, 2)[:, ::-1]
    return a.tobytes()


def swap32(b: bytes) -> bytes:
    a = np.frombuffer(b, dtype=np.uint8).copy()
    a = a[:len(a) // 4 * 4].reshape(-1, 4)[:, ::-1]
    return a.tobytes()


# ---------------------------------------------------------------- DDS de PC
def _dds(d: bytes) -> dict:
    if d[:4] != b"DDS ":
        raise ValueError("no es un DDS")
    h, w = struct.unpack_from("<II", d, 12)
    mips = max(1, struct.unpack_from("<I", d, 28)[0])
    fourcc = d[84:88]
    bits = struct.unpack_from("<I", d, 88)[0]
    caps2 = struct.unpack_from("<I", d, 112)[0]
    cube = bool(caps2 & 0x200)
    if fourcc == b"DXT1":
        kind, bpb, block = "dxt1", 8, 4
    elif fourcc in (b"DXT5", b"DXT4", b"DXT3", b"DXT2"):
        kind, bpb, block = "dxt5", 16, 4
    elif fourcc == b"\0\0\0\0" and bits == 32:
        kind, bpb, block = "8888", 4, 1
    else:
        raise ValueError(f"DDS no soportado: {fourcc!r} {bits} bits")
    return dict(w=w, h=h, mips=mips, kind=kind, bpb=bpb, block=block, cube=cube, data=d[128:])


def _level_size(w: int, h: int, block: int, bpb: int) -> int:
    return max(1, (w + block - 1) // block) * max(1, (h + block - 1) // block) * bpb


def _faces_and_level(dd: dict, level: int) -> tuple[list[bytes], int, int]:
    """Datos del nivel `level` de cada cara (1 o 6) y su tamano."""
    faces = 6 if dd["cube"] else 1
    chain = sum(_level_size(max(1, dd["w"] >> m), max(1, dd["h"] >> m), dd["block"], dd["bpb"]) for m in range(dd["mips"]))
    w, h = max(1, dd["w"] >> level), max(1, dd["h"] >> level)
    start = sum(_level_size(max(1, dd["w"] >> m), max(1, dd["h"] >> m), dd["block"], dd["bpb"]) for m in range(level))
    n = _level_size(w, h, dd["block"], dd["bpb"])
    return [dd["data"][f * chain + start: f * chain + start + n] for f in range(faces)], w, h


def _d3d_header(kind: str, w: int, h: int, cube: bool) -> bytes:
    hd = bytearray(_D3D_CUBE if cube else _D3D_2D)
    d0, d1, d2, d3, d4, d5 = struct.unpack_from(">6I", hd, 28)
    fmt = {"dxt1": XE_DXT1, "dxt5": XE_DXT45, "8888": XE_8888}[kind]
    pitch = _align(w, 128 if kind != "8888" else 32) // 32
    d0 = (d0 & ~(0x1FF << 22)) | (pitch << 22)
    d1 = (d1 & ~0x3F) | fmt
    if kind != "8888":
        d1 = (d1 & ~(3 << 6)) | (1 << 6)          # 8in16
    d2 = (d2 & ~0x3FFFFFF) | (w - 1) | ((h - 1) << 13)
    d4 = d4 & ~(0xF << 6)                          # mipmax = 0: solo el nivel 0
    struct.pack_into(">6I", hd, 28, d0, d1, d2, d3, d4, d5)
    return bytes(hd)


IMAGE_MAGIC = (bytes([0x89]) + b"PNG", bytes([0xFF, 0xD8, 0xFF]))   # GHWT:DE tambien acepta PNG y JPEG dentro del .tex


def is_pc_tex(d: bytes) -> bool:
    if len(d) < 28 or struct.unpack_from(">I", d, 0)[0] != MAGIC:
        return False
    cnt, tbl = struct.unpack_from(">HI", d, 6)
    if not cnt:
        return False
    e = d[tbl:tbl + ENTRY]
    off = struct.unpack_from(">I", e, 28)[0]
    return e[2] == 0x13 and (d[off:off + 4] == b"DDS " or d[off:off + 4].startswith(IMAGE_MAGIC))


def _image_to_dds(blob: bytes, max_size: int) -> bytes:
    """PNG/JPEG -> DDS DXT1 (DXT5 si tiene transparencia), reducido a max_size. WoR solo lee texturas de GPU."""
    import io
    from PIL import Image
    im = Image.open(io.BytesIO(blob))
    im.load()
    im = im.convert("RGBA")
    if max(im.size) > max_size:
        k = max_size / max(im.size)
        im = im.resize((max(4, round(im.width * k)), max(4, round(im.height * k))), Image.LANCZOS)
    w, h = (im.width + 3) // 4 * 4, (im.height + 3) // 4 * 4   # bloques DXT completos
    if (w, h) != im.size:
        im = im.resize((w, h), Image.LANCZOS)
    alpha = im.getchannel("A").getextrema()[0] < 255
    out = io.BytesIO()
    im.save(out, "DDS", pixel_format="DXT5" if alpha else "DXT1")
    return out.getvalue()


def merge_pc_tex(*texs: bytes) -> bytes:
    """Un .tex de PC con las texturas de varios (para las mallas que se juntan en una con
    gh_scene.merge_scenes). Cabecera como la de los customs: tabla hash sin usar (0xEF), 6n+7 huecos."""
    entries = []
    seen = set()
    for d in texs:
        if not is_pc_tex(d):
            raise ValueError("merge_pc_tex: solo .tex de PC")
        cnt, tbl = struct.unpack_from(">HI", d, 6)
        for i in range(cnt):
            e = d[tbl + i * ENTRY:tbl + (i + 1) * ENTRY]
            if e[4:8] in seen:
                continue
            seen.add(e[4:8])
            off, size = struct.unpack_from(">II", e, 28)
            entries.append((bytearray(e), d[off:off + size]))
    n = len(entries)
    tbl = 0x1C + 4 * (6 * n + 7)
    head = bytearray(texs[0][:0x1C])
    struct.pack_into(">HI", head, 6, n, tbl)
    struct.pack_into(">I", head, 12, tbl + 44 * n)
    struct.pack_into(">I", head, 20, n.bit_length())
    struct.pack_into(">I", head, 24, 0x1C)
    head += bytes([0xEF]) * (tbl - len(head))
    data_at = tbl + ENTRY * n + 4 * n
    table, blob = bytearray(), bytearray()
    for e, data in entries:
        struct.pack_into(">II", e, 28, data_at + len(blob), len(data))
        table += e
        blob += data
    return bytes(head + table + bytes(4 * n) + blob)


def pc_to_x360(d: bytes, max_size: int = 1024, compress: bool = False) -> bytes:
    """.tex de PC (DDS dentro) -> .tex de X360 como las de WoR. Las texturas mayores que max_size usan el
    mipmap del DDS que cabe (la memoria de personajes de WoR es la de X360)."""
    if not is_pc_tex(d):
        return d
    cnt, tbl = struct.unpack_from(">HI", d, 6)
    head = bytearray(d[:tbl])
    entries = []
    for i in range(cnt):
        e = d[tbl + i * ENTRY: tbl + (i + 1) * ENTRY]
        off, size = struct.unpack_from(">II", e, 28)
        blob = d[off:off + size]
        dd = _dds(_image_to_dds(blob, max_size) if blob.startswith(IMAGE_MAGIC) else blob)
        # sin mipmap que quepa (o 32 bits sin comprimir cuando hace falta espacio): se recodifica a DXT
        if (compress and dd["kind"] == "8888") or (dd["mips"] == 1 and max(dd["w"], dd["h"]) > max_size):
            dd = _dds(_image_to_dds(blob, max_size))
        level = 0
        while level + 1 < dd["mips"] and max(dd["w"] >> level, dd["h"] >> level) > max_size:
            level += 1
        faces, w, h = _faces_and_level(dd, level)
        wb, hb = max(1, (w + dd["block"] - 1) // dd["block"]), max(1, (h + dd["block"] - 1) // dd["block"])
        data = b""
        for f in faces:
            t = tile(f, wb, hb, dd["bpb"])
            data += swap32(t) if dd["kind"] == "8888" else swap16(t)
        comp = {"dxt1": 1, "dxt5": 5, "8888": 0}[dd["kind"]]
        bpp = {"dxt1": 4, "dxt5": 8, "8888": 32}[dd["kind"]]
        entries.append(dict(src=e, w=w, h=h, comp=comp, bpp=bpp, data=data,
                            d3d=_d3d_header(dd["kind"], w, h, dd["cube"])))
    d3d_start = tbl + cnt * ENTRY
    d3d_end = d3d_start + cnt * D3D_HEADER
    struct.pack_into(">I", head, 12, d3d_end)
    table = bytearray()
    d3d = bytearray()
    blob = bytearray()
    data_start = _align(d3d_end, PAGE)
    for i, en in enumerate(entries):
        base = data_start + len(blob)
        blob += en["data"]
        blob += b"\0" * ((-len(blob)) % PAGE)
        size = len(en["data"])
        e = bytearray(en["src"])
        e[2] = 0x02
        struct.pack_into(">HHHHHHBBBB", e, 8, en["w"], en["h"], 1, en["w"], en["h"], 1, 1, en["bpp"], en["comp"], 0)
        struct.pack_into(">IIII", e, 24, base + size, d3d_start + i * D3D_HEADER, size, base)
        table += e
        d3d += en["d3d"]
    out = head + table + d3d
    out += b"\0" * (data_start - len(out))
    return bytes(out + blob)


# ---------------------------------------------------------------- .tex de X360: leer, unir, reducir
def x360_entries(d: bytes) -> list[dict]:
    """Entradas de un .tex de X360: clave, entrada de 40 bytes, cabecera D3D y datos (nivel 0 + mipmaps)."""
    if len(d) < 16 or struct.unpack_from(">I", d, 0)[0] != MAGIC:
        return []
    cnt, tbl = struct.unpack_from(">HI", d, 6)
    out = []
    for i in range(cnt):
        e = d[tbl + i * ENTRY: tbl + (i + 1) * ENTRY]
        if len(e) < ENTRY:
            break
        mip_off, d3d_off, size, off = struct.unpack_from(">IIII", e, 24)
        out.append(dict(key=struct.unpack_from(">I", e, 4)[0], entry=e, d3d=d[d3d_off:d3d_off + D3D_HEADER],
                        data=d[off:off + size], mip_rel=mip_off - off))
    return out


def x360_keys(d: bytes) -> set[int]:
    return {e["key"] for e in x360_entries(d)}


def build_x360(head: bytes, entries: list[dict]) -> bytes:
    """Reconstruye un .tex de X360 (cabecera de `head`) con las entradas dadas (ver x360_entries)."""
    tbl = struct.unpack_from(">I", head, 8)[0]
    h = bytearray(head[:tbl])
    cnt = len(entries)
    d3d_start = tbl + cnt * ENTRY
    d3d_end = d3d_start + cnt * D3D_HEADER
    struct.pack_into(">H", h, 6, cnt)
    struct.pack_into(">I", h, 12, d3d_end)
    data_start = _align(d3d_end, PAGE)
    table, d3d, blob = bytearray(), bytearray(), bytearray()
    for i, en in enumerate(entries):
        if not 0 < en["mip_rel"] < len(en["data"]):
            en = _without_mips(en)      # mipmaps fuera de su bloque (compartidos con otra textura): fuera
        base = data_start + len(blob)
        blob += en["data"]
        blob += b"\0" * ((-len(blob)) % PAGE)
        e = bytearray(en["entry"])
        struct.pack_into(">IIII", e, 24, base + en["mip_rel"], d3d_start + i * D3D_HEADER, len(en["data"]), base)
        table += e
        d3d += en["d3d"]
    out = h + table + d3d
    out += b"\0" * (data_start - len(out))
    return bytes(out + blob)


def merge_x360(base: bytes, extra: list[dict]) -> bytes:
    """Anade a un .tex de X360 las entradas `extra` (de x360_entries de otros .tex) que no tenga ya."""
    have = x360_keys(base)
    add = [e for e in extra if e["key"] not in have]
    if not add:
        return base
    return build_x360(base, x360_entries(base) + add)


def _without_mips(en: dict) -> dict:
    """La entrada solo con el nivel 0: mipmaps = 1 y mipmax = 0 en la cabecera D3D."""
    lvl0 = en["mip_rel"] if 0 < en["mip_rel"] < len(en["data"]) else len(en["data"])
    e = bytearray(en["entry"])
    e[20] = 1                                       # mipmaps = 1
    d = bytearray(en["d3d"])
    if len(d) >= 48:                                # mipmax = 0 (bits 6..9 de la palabra en +44)
        w = struct.unpack_from(">I", d, 44)[0]
        struct.pack_into(">I", d, 44, w & ~(0xF << 6))
    return dict(en, entry=bytes(e), d3d=bytes(d), data=en["data"][:lvl0], mip_rel=lvl0)


def shrink_x360(raw_tex: bytes, max_bytes: int) -> bytes:
    """Quita los mipmaps (el juego solo usa el nivel 0) si el .tex pasa de max_bytes."""
    if len(raw_tex) <= max_bytes:
        return raw_tex
    ents = x360_entries(raw_tex)
    if not ents:
        return raw_tex
    return build_x360(raw_tex, [_without_mips(en) for en in ents])


# ---------------------------------------------------------------- comprobacion
def _check(out_dir: str) -> None:
    """Deshace el tiled de unas texturas de WoR (cas_pieces) y las guarda en PNG para mirarlas."""
    import sys
    from pathlib import Path
    from PIL import Image
    root = Path(__file__).resolve().parents[5]
    sys.path.insert(0, str(Path(__file__).parent))
    import cas_archive as ca
    A = root / "re-wor/assets/data/pak/archive"
    rows, _ = ca.read_index((A / "cas_pieces.pak.xen").read_bytes())
    tex = next(r for r in rows if r.type == ca.qbkey(".tex") and r.usize > 2_000_000)
    d = ca.read_piece(A / "cas_pieces.pab.xen", tex)
    cnt, tbl = struct.unpack_from(">HI", d, 6)
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    for i in range(cnt):
        e = d[tbl + i * ENTRY: tbl + (i + 1) * ENTRY]
        w, h = struct.unpack_from(">HH", e, 8)
        comp = e[22]
        if comp not in (1, 5):
            continue
        base = struct.unpack_from(">I", e, 36)[0]
        bpb = 8 if comp == 1 else 16
        wb, hb = w // 4, h // 4
        lin = swap16(untile(d[base:], wb, hb, bpb))
        dds = bytearray(128)
        struct.pack_into("<4sIIIIIII", dds, 0, b"DDS ", 124, 0x1007, h, w, len(lin), 0, 1)
        struct.pack_into("<II4s", dds, 76, 32, 4, b"DXT1" if comp == 1 else b"DXT5")
        struct.pack_into("<I", dds, 108, 0x1000)
        p = Path(out_dir) / f"wor_tex_{i}.dds"
        p.write_bytes(bytes(dds) + lin)
        Image.open(p).convert("RGB").save(p.with_suffix(".png"))
        print(p.with_suffix(".png"), w, h, comp)
        if i > 4:
            break


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 2 and sys.argv[1] == "--check":
        _check(sys.argv[2])
