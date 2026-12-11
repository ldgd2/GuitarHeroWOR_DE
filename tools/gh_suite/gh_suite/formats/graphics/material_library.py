"""Libreria de materiales de Neversoft (fxfiles/MaterialLibrary.bin.xen): materiales con sus parametros y shaders.

Cabecera (big-endian): 'MATL', u32 version (3 en World Tour / Smash Hits, 4 en GH5 / Band Hero / WoR), u32 n,
u32 tamano de la parte de datos, n x u32 offset de su registro. Los offsets de dentro son relativos al final de esa
tabla mas una palabra (20 + 4n). Material: +4 nombre, +8 checksum (la tabla del juego va ordenada
por el), +24 numero de pasadas, +28 su bloque de pasadas (88 bytes cada una). Detras de los datos va el microcodigo.

Paquete de shaders para re-wor: mods/shaders/<Juego>/fxfiles/MaterialLibrary.bin.xen (la del juego, sin comprimir y
sin tocar) y shaders.toml con el nombre a mostrar. Se elige en Options > Graphics > Shaders; la carga
src/de/material_loader.cpp en memoria propia y sus materiales ganan a los de WoR (no se mezcla ni reempaqueta).
"""
from __future__ import annotations

import re
import struct
from dataclasses import dataclass
from pathlib import Path

from wor_pak import dechnk

VERSION_WOR = 4


@dataclass
class MaterialLibrary:
    version: int
    checksums: list[int]
    raw: bytes


def read(data: bytes) -> MaterialLibrary:
    if data[:4] == b"CHNK":
        data = dechnk(data)
    if data[:4] != b"MATL":
        raise ValueError("no es una libreria de materiales (falta 'MATL')")
    _, version, n, _ = struct.unpack_from(">4sIII", data, 0)
    base = 16 + 4 * n
    offs = struct.unpack_from(f">{n}I", data, 16)
    sums = [struct.unpack_from(">I", data, base + o + 12)[0] for o in offs]
    return MaterialLibrary(version, sums, data)


def find_library(game_root: Path) -> Path:
    """La libreria del juego: la sin comprimir si esta (data/fxfiles), si no la de compressed/FXFILES."""
    hits = [p for p in game_root.rglob("*") if p.name.lower() == "materiallibrary.bin.xen"]
    if not hits:
        raise FileNotFoundError(f"no hay fxfiles/MaterialLibrary.bin.xen en {game_root}")
    hits.sort(key=lambda p: ("compressed" in str(p).lower(), len(str(p))))
    return hits[0]


def pack_name(game_root: Path) -> tuple[str, str]:
    """(carpeta, nombre a mostrar) a partir de la carpeta del juego."""
    shown = re.sub(r"\s+", " ", game_root.name.replace("Guitar Hero - ", "Guitar Hero ")).strip()
    folder = re.sub(r"[^A-Za-z0-9]+", "_", shown).strip("_")
    return folder, shown


def build_pack(game_root: str | Path, out_root: str | Path, wor_assets: str | Path) -> dict:
    game_root, out_root = Path(game_root), Path(out_root)
    src = find_library(game_root)
    lib = read(src.read_bytes())
    wor = read((Path(wor_assets) / "data" / "fxfiles" / "MaterialLibrary.bin.xen").read_bytes())
    folder, shown = pack_name(game_root)
    shared = set(lib.checksums) & set(wor.checksums)
    res = {
        "juego": shown,
        "origen": str(src),
        "version": lib.version,
        "materiales": len(lib.checksums),
        "en_comun_con_wor": len(shared),
        "solo_en_wor": len(set(wor.checksums) - shared),
        "solo_en_el_juego": len(set(lib.checksums) - shared),
    }
    if lib.version != VERSION_WOR:
        res["error"] = (f"version {lib.version} de la libreria: WoR usa la {VERSION_WOR}; "
                        "la conversion de World Tour / Smash Hits aun no esta hecha")
        return res
    dest = out_root / folder
    (dest / "fxfiles").mkdir(parents=True, exist_ok=True)
    (dest / "fxfiles" / "MaterialLibrary.bin.xen").write_bytes(lib.raw)   # tal cual: re-wor la carga sin reglas de WoR
    (dest / "shaders.toml").write_text(
        f'# Paquete de shaders generado por gh_suite (convert shaders)\nnombre = "{shown}"\n'
        f"materiales = {len(lib.checksums)}\nen_comun_con_wor = {len(shared)}\n", encoding="utf-8")
    res["paquete"] = str(dest)
    return res
