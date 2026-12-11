"""Entrada antigua: con --wt llama a port_gh_ui.py (la herramienta actual, para World Tour y sus hermanos).

Aqui solo queda lo que comparten (rutas y lista de nombres) y --texturas, la primera prueba: cambiar dentro de los paks de
WoR las texturas que existen en World Tour con la misma clave. Se descarto: dibuja lo de WT con la logica de WoR. Reglas
que respeta (cada una costo un cuelgue): pak/ui_shared no puede crecer, y lo comprimido (CHNK) sigue comprimido.
"""
from __future__ import annotations

import argparse
import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[8]
sys.path.insert(0, str(ROOT / "tools" / "gh_suite" / "gh_suite" / "converting" / "wtde2wor"))

from wor_pak import chnk, compact_pak, dechnk, read_pak  # noqa: E402
from wt_chart import qbkey  # noqa: E402

IMG = qbkey(".img")
TEX = qbkey(".tex")
PAGE = 0x1000
TEX_MAGIC = 0xFACECAA7

# Los temas de interfaz se dejan en assets/data/pak/mods/ui/<tema> (como songs/characters/venues);
# universal_mod_converter.py (run_game.bat) los instala en re-wor/mods/ui/<tema>, que es lo que carga el juego.
MOD_DIR = ROOT / "re-wor" / "assets" / "data" / "pak" / "mods" / "ui" / "GH_WorldTour"
WOR_DATA = ROOT / "re-wor" / "assets" / "data"

# (ruta del PAK dentro de data/, ruta del PAK equivalente en WT, el resultado no puede crecer)
TARGETS = [
    ("zones/z_in_game.pak.xen", "COMPRESSED/ZONES/z_in_game.pak.xen", False),
    ("pak/ui_shared.pak.xen", "COMPRESSED/PAK/ui_shared.pak.xen", True),
]


def load_keys() -> dict[int, str]:
    keys: dict[int, str] = {}
    for p in (ROOT / "tools" / "ghsdk" / "SDKCode" / "Checksums").glob("*.txt"):
        for line in p.read_text(encoding="latin1", errors="ignore").splitlines():
            parts = line.split(" ", 1)
            if len(parts) == 2:
                try:
                    keys[int(parts[0], 16)] = parts[1].strip()
                except ValueError:
                    pass
    return keys


def short(keys: dict[int, str], k: int) -> str:
    return keys.get(k, hex(k)).replace("\\", "/").split("/")[-1]


# ----------------------------------------------------------------------------- .tex de X360
def tex_parse(b: bytes) -> list[dict]:
    """Cabecera FACECAA7 + tabla de entradas de 40 bytes (+24: u32 mips, u32 cabecera D3D de 52 bytes,
    u32 tamano del bloque, u32 nivel 0). Varias texturas pueden compartir memoria (tamano 0, mipmaps dentro
    del bloque de otra), por eso nunca se reordena el archivo."""
    if struct.unpack_from(">I", b, 0)[0] != TEX_MAGIC:
        raise ValueError("no es una .tex")
    n = struct.unpack_from(">H", b, 6)[0]
    tab = struct.unpack_from(">I", b, 8)[0]
    ents = []
    for i in range(n):
        at = tab + i * 40
        raw = b[at:at + 40]
        if struct.unpack_from(">H", raw, 0)[0] != 0x0A28:
            raise ValueError(f"entrada {i} de la .tex no valida")
        key = struct.unpack_from(">I", raw, 4)[0]
        mip, d3d, size, lvl0 = struct.unpack_from(">IIII", raw, 24)
        if d3d + 52 > len(b) or lvl0 + size > len(b):
            raise ValueError(f"entrada {i} fuera del archivo")
        ents.append(dict(at=at, raw=raw, key=key, mip=mip, d3d_off=d3d, d3d=b[d3d:d3d + 52], size=size, lvl0=lvl0))
    return ents


def _self_contained(e: dict) -> bool:
    """Bloque propio: tiene tamano y sus mipmaps empiezan dentro o justo al final del bloque."""
    return e["size"] > 0 and e["lvl0"] <= e["mip"] <= e["lvl0"] + e["size"]


def tex_swap(wor: bytes, wt: bytes) -> tuple[bytes, int]:
    """Cambia las subtexturas de la .tex de WoR que tambien estan (misma clave) en la de WT.
    El archivo de WoR queda igual; los datos de WT se anaden al final y solo cambian la entrada
    (40 bytes) y su cabecera D3D (52 bytes, en el mismo sitio)."""
    out = bytearray(wor)
    out += b"\0" * ((-len(out)) % PAGE)
    src = {e["key"]: e for e in tex_parse(wt) if _self_contained(e)}
    n = 0
    for e in tex_parse(wor):
        w = src.get(e["key"])
        if w is None:
            continue
        base = len(out)
        block = wt[w["lvl0"]:w["lvl0"] + w["size"]]
        out += block + b"\0" * ((-len(block)) % PAGE)
        raw = bytearray(w["raw"])
        struct.pack_into(">IIII", raw, 24, base + (w["mip"] - w["lvl0"]), e["d3d_off"], w["size"], base)
        out[e["at"]:e["at"] + 40] = raw
        out[e["d3d_off"]:e["d3d_off"] + 52] = w["d3d"]
        n += 1
    return bytes(out), n


# ----------------------------------------------------------------------------- PAK
def read_entries(p: Path):
    raw = p.read_bytes()
    return raw, read_pak(dechnk(raw))[0]


def port_pak(rel: str, wt_rel: str, no_grow: bool, wt_root: Path, keys: dict[int, str], log: list[str]) -> bytes | None:
    wor_raw, wor = read_entries(WOR_DATA / rel)
    _, wt = read_entries(wt_root / wt_rel)
    wt_img = {e.name: e for e in wt if e.type == IMG}
    wt_tex = {short(keys, e.fullname).lower(): e for e in wt if e.type == TEX}

    replace: dict[int, bytes] = {}
    growth: dict[int, int] = {}
    for e in wor:
        if e.type == IMG and e.name in wt_img:
            new = wt_img[e.name].data
            if new != e.data:
                replace[e.fullname] = new
                growth[e.fullname] = len(new) - len(e.data)
        elif e.type == TEX:
            w = wt_tex.get(short(keys, e.fullname).lower())
            if w is not None:
                new, n = tex_swap(e.data, w.data)
                if n:
                    replace[e.fullname] = new
                    growth[e.fullname] = len(new) - len(e.data)
                    log.append(f"  {short(keys, e.fullname)}: {n} subtexturas de WT")
    if not replace:
        return None

    orig = dechnk(wor_raw)
    out = compact_pak(orig, replace)
    if no_grow:
        # Quitar primero las que mas crecen hasta caber en el tamano del original.
        for k in sorted(growth, key=lambda k: -growth[k]):
            if len(out) <= len(orig):
                break
            if growth[k] <= 0:
                break
            del replace[k]
            out = compact_pak(orig, replace)
        if len(out) > len(orig):
            raise RuntimeError(f"{rel}: no cabe en el tamano original ({len(out)} > {len(orig)})")

    imgs = sum(1 for e in wor if e.fullname in replace and e.type == IMG)
    log.append(f"{rel}: {imgs} imagenes cambiadas, {len(out)} bytes (original {len(orig)})")
    names = sorted(short(keys, e.name if keys.get(e.name) else e.fullname) for e in wor
                   if e.fullname in replace and e.type == IMG)
    log.append("  " + ", ".join(names))
    return chnk(out) if wor_raw[:4] == b"CHNK" else out


def verify(data: bytes, rel: str) -> None:
    """El PAK resultante debe leerse entero y cada .tex debe volver a parsearse."""
    ents = read_pak(dechnk(data))[0]
    _, orig = read_entries(WOR_DATA / rel)
    if len(ents) != len(orig):
        raise RuntimeError(f"{rel}: {len(ents)} entradas, el original tiene {len(orig)}")
    for e in ents:
        if e.type == TEX:
            tex_parse(e.data)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--wt", default=os.environ.get("GHWT_DATA"), help="carpeta DATA de GH World Tour (X360)")
    ap.add_argument("--out", default=str(MOD_DIR), help="carpeta del mod")
    ap.add_argument("--texturas", action="store_true", help="solo cambiar texturas por clave (pruebas)")
    args = ap.parse_args()
    if not args.wt:
        ap.error("falta --wt con la carpeta DATA de World Tour (la que contiene COMPRESSED/)")
    if not args.texturas:
        import port_gh_ui
        return port_gh_ui.main(["--juego", "world_tour", "--data", args.wt, "--out", args.out])
    # Descartada por defecto: cambiar texturas dentro de las pantallas de WoR las dibuja con la logica de WoR (avisos
    # duplicados, piezas que no encajan).
    keys, log = load_keys(), []
    for rel, wt_rel, no_grow in TARGETS:
        data = port_pak(rel, wt_rel, no_grow, Path(args.wt), keys, log)
        if data is not None:
            verify(data, rel)
            dst = Path(args.out) / "data" / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
    print("\n".join(log))
    return 0


if __name__ == "__main__":
    sys.exit(main())
