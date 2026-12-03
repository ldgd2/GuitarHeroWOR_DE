"""Juegos de Xbox 360 en formato GOD (Games on Demand): cabecera LIVE + carpeta <hash>.data con Data0000...

Cada DataNNNN ocupa 0xA290000 bytes: un bloque de hash maestro (0x1000) y despues 0xCB grupos de
[bloque de hash 0x1000 + 0xCC bloques de datos de 0x1000]. Los bloques de datos, uno detras de otro y saltando
los de hash, forman la imagen del disco (XDVDFS, como una ISO de Xbox: cabecera MICROSOFT*XBOX*MEDIA en el
sector 32 de la particion, sectores de 0x800 bytes, directorios en arbol binario).
"""
from __future__ import annotations

import struct
from pathlib import Path

BLOCK = 0x1000
PER_GROUP = 0xCC
GROUPS = 0xCB
PER_PART = PER_GROUP * GROUPS
SECTOR = 0x800
MAGIC = b"MICROSOFT*XBOX*MEDIA"


def find_data_dir(root: Path) -> Path | None:
    """La carpeta *.data con Data0000 dentro de una carpeta GOD (o la propia carpeta si ya lo es)."""
    root = Path(root)
    if (root / "Data0000").exists():
        return root
    for p in sorted(root.rglob("Data0000")):
        return p.parent
    return None


class God:
    def __init__(self, data_dir: Path):
        self.parts = sorted(Path(data_dir).glob("Data[0-9][0-9][0-9][0-9]"))
        if not self.parts:
            raise FileNotFoundError(f"sin Data0000 en {data_dir}")
        self._fh: dict[int, object] = {}
        self.base = 0
        self.base = self._find_base()

    def close(self) -> None:
        for f in self._fh.values():
            f.close()
        self._fh.clear()

    def _raw(self, part: int, off: int, n: int) -> bytes:
        f = self._fh.get(part)
        if f is None:
            f = self._fh[part] = open(self.parts[part], "rb")
        f.seek(off)
        return f.read(n)

    def read_logical(self, off: int, n: int) -> bytes:
        out = bytearray()
        while n > 0:
            blk, inner = divmod(off, BLOCK)
            part, b = divmod(blk, PER_PART)
            group, gb = divmod(b, PER_GROUP)
            phys = BLOCK + group * (BLOCK + PER_GROUP * BLOCK) + BLOCK + gb * BLOCK + inner
            k = min(n, BLOCK - inner)
            out += self._raw(part, phys, k)
            off += k
            n -= k
        return bytes(out)

    def _find_base(self) -> int:
        for blk in range(4096):
            d = self.read_logical(blk * BLOCK, BLOCK)
            for o in range(0, BLOCK, SECTOR):
                if d[o:o + 20] == MAGIC:
                    return blk * BLOCK + o - 32 * SECTOR
        raise ValueError("GOD: no se encuentra la cabecera XDVDFS")

    def _read(self, sector: int, n: int) -> bytes:
        return self.read_logical(self.base + sector * SECTOR, n)

    def files(self) -> dict[str, tuple[int, int]]:
        """{ruta en mayusculas con '/': (sector, tamano)} de todos los archivos."""
        out: dict[str, tuple[int, int]] = {}
        sec, size = struct.unpack_from("<II", self._read(32, SECTOR), 20)
        self._walk(sec, size, "", out)
        return out

    def _walk(self, sector: int, size: int, prefix: str, out: dict) -> None:
        if not size:
            return
        d = self._read(sector, size)
        stack, seen = [0], set()
        while stack:
            o = stack.pop()
            if o in seen or o + 14 > len(d):
                continue
            seen.add(o)
            left, right, sec, sz, attr, nl = struct.unpack_from("<HHIIBB", d, o)
            if left == 0xFFFF:
                continue
            name = prefix + d[o + 14:o + 14 + nl].decode("latin1")
            if attr & 0x10:
                self._walk(sec, sz, name + "/", out)
            else:
                out[name.upper()] = (sec, sz)
            if left:
                stack.append(left * 4)
            if right:
                stack.append(right * 4)

    def read_file(self, sector: int, size: int) -> bytes:
        return self.read_logical(self.base + sector * SECTOR, size)
