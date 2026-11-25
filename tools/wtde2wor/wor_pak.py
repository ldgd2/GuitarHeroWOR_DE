"""Lectura/escritura de PAK de Neversoft (WoR) y del contenedor comprimido CHNK.

Entrada de PAK (32 bytes, big-endian):
  u32 tipo(QBKey ext), u32 offset (relativo a la propia entrada), u32 tamano, u32 ctx,
  u32 nombre completo (QBKey 'songs\\x.note'), u32 nombre corto, u32 padre, u32 flags
CHNK (cada bloque de hasta 0x80000 bytes descomprimidos, deflate crudo):
  'CHNK', u32 0x80, u32 tam_comprimido, u32 offset_siguiente (tamano del bloque alineado a 0x800,
  0xFFFFFFFF en el ultimo), u32 tamano_siguiente, u32 tam_descomprimido, u32 offset_descomprimido,
  relleno hasta 0x80, datos comprimidos, relleno hasta 0x800.
"""
from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass

from wt_chart import qbkey

LAST_TYPES = {qbkey(".last"), 0x2CB3EF3B}
CHUNK = 0x80000


@dataclass
class PakEntry:
    type: int
    ctx: int
    fullname: int
    name: int
    parent: int
    flags: int
    data: bytes
    align: int = 32  # alineacion del dato (se conserva la del archivo original)


def dechnk(d: bytes) -> bytes:
    if d[:4] != b"CHNK":
        return d
    out = bytearray()
    off = 0
    while off + 0x80 <= len(d) and d[off:off + 4] == b"CHNK":
        hdr, comp, nxt, _ns, _dec, _doff = struct.unpack_from(">IIIIII", d, off + 4)
        raw = d[off + hdr: off + hdr + comp]
        try:
            out += zlib.decompress(raw, -15)
        except zlib.error:
            out += zlib.decompress(raw)
        if nxt in (0, 0xFFFFFFFF):
            break
        off += nxt
    return bytes(out)


def chnk(data: bytes) -> bytes:
    blocks = []
    for i in range(0, max(len(data), 1), CHUNK):
        part = data[i:i + CHUNK]
        co = zlib.compressobj(9, zlib.DEFLATED, -15)
        comp = co.compress(part) + co.flush()
        total = (0x80 + len(comp) + 0x7FF) & ~0x7FF
        blocks.append((part, comp, total, i))
    out = bytearray()
    for idx, (part, comp, total, doff) in enumerate(blocks):
        last = idx == len(blocks) - 1
        nxt = 0xFFFFFFFF if last else total
        nsize = 0 if last else blocks[idx + 1][2]
        head = b"CHNK" + struct.pack(">IIIIII", 0x80, len(comp), nxt, nsize, len(part), doff)
        out += head + b"\0" * (0x80 - len(head)) + comp
        out += b"\0" * (total - 0x80 - len(comp))
    return bytes(out)


def read_pak(d: bytes) -> tuple[list[PakEntry], PakEntry | None, int]:
    """Devuelve (entradas, entrada .last, offset del primer dato)."""
    d = dechnk(d)
    entries: list[PakEntry] = []
    last = None
    off = 0
    first_data = len(d)
    while off + 32 <= len(d):
        t, o, size, ctx, full, name, parent, flags = struct.unpack_from(">IIIIIIII", d, off)
        if t in LAST_TYPES or (size == 0 and o == 0):
            last = PakEntry(t, ctx, full, name, parent, flags, d[off + o: off + o + size] if o else b"")
            break
        start = off + o
        first_data = min(first_data, start)
        al = 32
        while al < 0x1000 and start % (al * 2) == 0:
            al *= 2
        entries.append(PakEntry(t, ctx, full, name, parent, flags, d[start:start + size], al))
        off += 32
    return entries, last, first_data


def patch_pak(pak: bytes, replace: dict[int, bytes], align: int = 128) -> bytes:
    """Sustituye el dato de las entradas indicadas (por fullname QBKey) sin mover el resto:
    los datos nuevos se anaden al final (antes de .last); las demas entradas quedan intactas."""
    d = bytearray(dechnk(pak))
    entries = []
    off = 0
    last_idx = None
    while off + 32 <= len(d):
        t, o, size = struct.unpack_from(">III", d, off)
        if t in LAST_TYPES or (size == 0 and o == 0):
            last_idx = off
            break
        entries.append(off)
        off += 32
    if last_idx is None:
        raise ValueError("PAK sin entrada .last")
    lt, lo, lsize = struct.unpack_from(">III", d, last_idx)
    end = last_idx + lo  # donde estaba el dato de .last
    body = d[:end]
    done = set()
    for eoff in entries:
        full = struct.unpack_from(">I", d, eoff + 16)[0]
        if full in replace:
            body += b"\x00" * ((-len(body)) % align)
            struct.pack_into(">II", body, eoff + 4, len(body) - eoff, len(replace[full]))
            body += replace[full]
            done.add(full)
    missing = set(replace) - done
    if missing:
        raise KeyError(f"Entradas no encontradas en el PAK: {[hex(m) for m in missing]}")
    body += b"\x00" * ((-len(body)) % 32)
    struct.pack_into(">I", body, last_idx + 4, len(body) - last_idx)
    body += b"\xab\xab\xab\xab"
    body += b"\x00" * ((-len(body)) % 16)
    body += b"\xab" * ((-len(body)) % 0x1000)
    return bytes(body)


def compact_pak(pak: bytes, replace: dict[int, bytes] | None = None, drop_types: set[int] = frozenset()) -> bytes:
    """Reescribe el PAK sin huecos: sustituye los datos de `replace` (por fullname) y quita las entradas de
    `drop_types`. Cada dato conserva la alineacion que tenia en el original (hasta 0x1000), en el mismo orden."""
    d = dechnk(pak)
    replace = replace or {}
    rows = []
    off = 0
    last = None
    while off + 32 <= len(d):
        h = bytearray(d[off:off + 32])
        t, o, size = struct.unpack_from(">III", h, 0)
        if t in LAST_TYPES or (size == 0 and o == 0):
            last = h
            break
        if t not in drop_types:
            full = struct.unpack_from(">I", h, 16)[0]
            a = off + o
            align = 32
            while align < 0x1000 and a % (align * 2) == 0:
                align *= 2
            rows.append((h, replace.get(full, d[a:a + size]), align))
        off += 32
    if last is None:
        raise ValueError("PAK sin entrada .last")
    head = (len(rows) + 1) * 32
    first = struct.unpack_from(">I", d, 4)[0]          # el primer dato empieza tras la zona de cabeceras
    body = bytearray(max(head, first))
    for i, (h, data, align) in enumerate(rows):
        body += b"\x00" * ((-len(body)) % align)
        struct.pack_into(">II", h, 4, len(body) - i * 32, len(data))
        body[i * 32:i * 32 + 32] = h
        body += data
    li = len(rows) * 32
    body += b"\x00" * ((-len(body)) % 32)
    struct.pack_into(">II", last, 4, len(body) - li, struct.unpack_from(">I", last, 8)[0])
    body[li:li + 32] = last
    body += b"\xab\xab\xab\xab"
    body += b"\x00" * ((-len(body)) % 16)
    body += b"\xab" * ((-len(body)) % 0x1000)
    return bytes(body)


TYPE_ALIGN = {0x745DCD45: 128}  # medido sobre las 167 canciones vanilla; el resto 32


def _ext_key(ext: str) -> int:
    import zlib
    return (~zlib.crc32(ext.encode())) & 0xFFFFFFFF


# en los paks de zona estos tipos van siempre a 4096 (datos que el motor usa en su sitio: texturas, escenas...)
for _ext in (".tex", ".scn", ".skin", ".img", ".table"):
    TYPE_ALIGN[_ext_key(_ext)] = 4096


def write_pak(entries: list[PakEntry], header_area: int = 0x1000, last: PakEntry | None = None) -> bytes:
    """Reconstruye un PAK compacto (mismo orden de entradas, alineacion por tipo)."""
    n = len(entries) + 1
    head_size = max(header_area, (n * 32 + 0xFFF) & ~0xFFF)
    out = bytearray(head_size)
    for i, e in enumerate(entries):
        a = TYPE_ALIGN.get(e.type, 32)
        out += bytes((-len(out)) % a)
        struct.pack_into(">IIIIIIII", out, i * 32, e.type, len(out) - i * 32, len(e.data), e.ctx,
                         e.fullname, e.name, e.parent, e.flags)
        out += e.data
    out += bytes((-len(out)) % 32)
    li = len(entries) * 32
    lf = (last.ctx, last.fullname, last.name, last.parent, last.flags) if last else (0, 0, 0, 0, 0)
    struct.pack_into(">IIIIIIII", out, li, 0x2CB3EF3B, len(out) - li, 4, *lf)
    out += bytes([0xAB] * 4)
    out += bytes((-len(out)) % 16)
    out += bytes([0xAB] * ((-len(out)) % 0x1000))
    if len(out) < 0x8000:
        out += bytes([0xAB] * (0x8000 - len(out)))
    return bytes(out)


def prepend_entries(pak: bytes, new: list[PakEntry], patch: dict[int, bytes] | None = None) -> bytes:
    """Anade entradas al PRINCIPIO de un PAK (como WoR pone sus .qb y .snp de zona, antes de los grupos de
    escena .tex/.scn/.nqb) sin recolocar lo que ya tiene: los datos originales se desplazan en bloque un
    multiplo de 0x1000, asi que cada uno conserva su alineacion exacta. Recolocarlos (write_pak) o poner las
    entradas nuevas detras del ultimo grupo de escena hace que WoR se cierre al cargar la zona.
    `patch` sustituye el dato de entradas existentes (por fullname) con otro del MISMO tamano.
    Devuelve el pak sin comprimir."""
    d = bytearray(dechnk(pak))
    heads = []
    off = 0
    while off + 32 <= len(d):
        h = list(struct.unpack_from(">IIIIIIII", d, off))
        heads.append(h)
        if h[0] in LAST_TYPES or (h[2] == 0 and h[1] == 0):
            break
        off += 32
    else:
        raise ValueError("PAK sin entrada .last")
    first = min(i * 32 + h[1] for i, h in enumerate(heads))
    for full, data in (patch or {}).items():
        for i, h in enumerate(heads[:-1]):
            if h[4] == full:
                if len(data) != h[2]:
                    raise ValueError(f"el parche de {full:08x} cambia el tamano")
                d[i * 32 + h[1]: i * 32 + h[1] + h[2]] = data
                break
        else:
            raise KeyError(f"entrada {full:08x} no encontrada")
    n = len(heads) + len(new)
    table = max(first, (n * 32 + 0xFFF) & ~0xFFF)
    blob = bytearray()
    new_offs = []
    for e in new:
        blob += bytes((-(table + len(blob))) % max(e.align, TYPE_ALIGN.get(e.type, 32)))
        new_offs.append(table + len(blob))
        blob += e.data
    blob += bytes((-(table + len(blob))) % 0x1000)
    shift = table + len(blob) - first   # multiplo de 0x1000: el resto conserva la alineacion
    out = bytearray(table) + blob + d[first:]
    for i, (e, p) in enumerate(zip(new, new_offs)):
        struct.pack_into(">IIIIIIII", out, i * 32, e.type, p - i * 32, len(e.data), e.ctx, e.fullname, e.name,
                         e.parent, e.flags)
    for j, h in enumerate(heads):
        i = len(new) + j
        h = list(h)
        h[1] = (j * 32 + h[1] + shift) - i * 32
        struct.pack_into(">IIIIIIII", out, i * 32, *h)
    return bytes(out)


def append_entries(pak: bytes, new: list[PakEntry], patch: dict[int, bytes] | None = None) -> bytes:
    """Anade entradas al FINAL de un PAK sin mover nada de lo que ya tiene. OJO: en paks de zona WoR se cierra
    si las entradas quedan detras del ultimo grupo de escena; para eso usar prepend_entries.
    Devuelve el pak sin comprimir."""
    d = bytearray(dechnk(pak))
    heads = []
    off = 0
    last_idx = None
    first_data = len(d)
    while off + 32 <= len(d):
        t, o, size = struct.unpack_from(">III", d, off)
        if t in LAST_TYPES or (size == 0 and o == 0):
            last_idx = off
            break
        heads.append((off, o, size))
        first_data = min(first_data, off + o)
        off += 32
    if last_idx is None:
        raise ValueError("PAK sin entrada .last")
    if last_idx + 32 * (len(new) + 1) > first_data:
        raise ValueError("no cabe la tabla de entradas ampliada antes del primer dato")
    for full, data in (patch or {}).items():
        for hoff, o, size in heads:
            if struct.unpack_from(">I", d, hoff + 16)[0] == full:
                if len(data) != size:
                    raise ValueError(f"el parche de {full:08x} cambia el tamano")
                d[hoff + o: hoff + o + size] = data
                break
        else:
            raise KeyError(f"entrada {full:08x} no encontrada")
    last_head = bytes(d[last_idx:last_idx + 32])
    end = max([hoff + o + size for hoff, o, size in heads] or [first_data])
    body = d[:end]
    for i, e in enumerate(new):
        h = last_idx + 32 * i
        body += bytes((-len(body)) % max(e.align, TYPE_ALIGN.get(e.type, 32)))
        struct.pack_into(">IIIIIIII", body, h, e.type, len(body) - h, len(e.data), e.ctx, e.fullname, e.name,
                         e.parent, e.flags)
        body += e.data
    body += bytes((-len(body)) % 32)
    li = last_idx + 32 * len(new)
    body[li:li + 32] = last_head
    struct.pack_into(">II", body, li + 4, len(body) - li, 4)
    body += b"\xab" * 4
    body += bytes((-len(body)) % 16)
    body += b"\xab" * ((-len(body)) % 0x1000)
    return bytes(body)


def replace_entries(pak: bytes, replace: dict[int, bytes]) -> bytes:
    """Sustituye datos de entradas (por fullname) reconstruyendo el PAK compacto."""
    entries, last, first = read_pak(pak)
    found = set()
    for e in entries:
        if e.fullname in replace:
            e.data = replace[e.fullname]
            found.add(e.fullname)
    missing = set(replace) - found
    if missing:
        raise KeyError(f"Entradas no encontradas: {[hex(m) for m in missing]}")
    return write_pak(entries, header_area=first, last=last)
