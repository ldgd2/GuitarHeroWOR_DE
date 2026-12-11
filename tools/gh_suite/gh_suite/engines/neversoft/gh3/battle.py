"""Imagenes del modo batalla de Guitar Hero III (Xbox 360) para el modo batalla de re-wor.

Lee la zona global de GH3 (DATA/COMPRESSED/ZONES/global.pak/.pab, deflate) de una copia del juego del usuario,
en formato GOD (carpeta con Data0000...) o ya extraida (carpeta con DATA/), y mete sus imagenes de batalla
(cartas de ataque, marco del HUD, medidor de muerte, mano que roba, rayos, fondos de la ayuda...) en un pak
propio, pak/re_gh3_batalla.pak, que battle.q carga con LoadPak al entrar en el modo. Sale como mod:
re-wor/mods/_gh3_batalla. (Anadirlas a ui_shared.pak no sirve: el juego lo carga al arrancar en un hueco de
tamano fijo y se cierra si crece.)

Las .img de GH3 y de WoR son el mismo formato (0x0A28, version 0x11, cabecera D3D de Xenos y datos tiled):
se copian tal cual. WoR busca la textura de un elemento (texture = icon_attack_blast) por la clave del
nombre corto, que es el campo nombre de la entrada del pak de GH3.

Nada de esto va a git (son datos del juego): el mod esta en re-wor/mods, que se ignora.

uso: python tools/gh3/importar_batalla.py <carpeta de GH3 (GOD o extraida)>
"""
from __future__ import annotations

import argparse
import re
import struct
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools" / "wtde2wor"))

from gh_suite.containers.neversoft.god import God, find_data_dir  # noqa: E402
from wor_pak import PakEntry, _ext_key, read_pak, write_pak  # noqa: E402

GAME_PAK = ROOT / "re-wor" / "assets" / "data" / "pak" / "ui_shared.pak.xen"   # para no repetir nombres
PAK_NAME = "re_gh3_batalla.pak.xen"
MOD = ROOT / "re-wor" / "mods" / "_gh3_batalla"
IMG = _ext_key(".img")
# carpetas de la zona global de GH3 que se importan (rutas del diccionario gh3_keys del SDK)
WANTED = re.compile(r"/images/(battle/|hud/battle/|hud/effect_lightning/|menuscreens/boss/battle_help|"
                    r"hud/hud_rock_(bg_|lights_|needle))", re.I)   # + medidor de rock (aguja y zonas)
WOR_IMG_TAG = b"tfos"   # bytes 4..8 de las .img de WoR (en GH3 van otros)


def _keys() -> dict[int, str]:
    keys: dict[int, str] = {}
    path = ROOT / "tools" / "ghsdk" / "SDKCode" / "Checksums" / "gh3_keys.txt"
    for line in path.read_text(encoding="latin1", errors="ignore").splitlines():
        p = line.split(" ", 1)
        if len(p) == 2:
            try:
                keys.setdefault(int(p[0], 16), p[1].strip())
            except ValueError:
                pass
    return keys


def _inflate(d: bytes) -> bytes:
    try:
        return zlib.decompress(d, -15)
    except zlib.error:
        return d


def load_global_zone(src: Path) -> tuple[bytes, bytes]:
    """(pak, pab) de la zona global de GH3, descomprimidos."""
    src = Path(src)
    for base in (src, src / "DATA" / "COMPRESSED" / "ZONES", src / "COMPRESSED" / "ZONES"):
        if (base / "global.pak.xen").exists() and (base / "global.pab.xen").exists():
            return _inflate((base / "global.pak.xen").read_bytes()), _inflate((base / "global.pab.xen").read_bytes())
    data_dir = find_data_dir(src)
    if data_dir is None:
        raise FileNotFoundError(f"{src}: ni GH3 extraido (DATA/COMPRESSED/ZONES) ni formato GOD (Data0000)")
    god = God(data_dir)
    try:
        files = god.files()
        pak = files.get("DATA/COMPRESSED/ZONES/GLOBAL.PAK.XEN")
        pab = files.get("DATA/COMPRESSED/ZONES/GLOBAL.PAB.XEN")
        if not pak or not pab:
            raise FileNotFoundError("el GOD no tiene DATA/COMPRESSED/ZONES/global.pak/.pab (no es GH3?)")
        return _inflate(god.read_file(*pak)), _inflate(god.read_file(*pab))
    finally:
        god.close()


def battle_images(pak: bytes, pab: bytes) -> list[tuple[str, int, bytes]]:
    """[(ruta, clave del nombre, .img)] de las imagenes de batalla de la zona global."""
    keys = _keys()
    out = []
    o = 0
    while o + 32 <= len(pak):
        t, off, size, _ctx, full, name, _par, _fl = struct.unpack_from(">8I", pak, o)
        if t in (0x2CB3EF3B, 0xB524565F) or (t == 0 and size == 0):
            break
        label = keys.get(full, "")
        if t == IMG and WANTED.search(label):
            start = o + off - len(pak)
            img = bytearray(pab[start:start + size])
            if img[:2] != bytes([0x0A, 0x28]):
                raise ValueError(f"{label}: no es una .img")
            img[4:8] = WOR_IMG_TAG
            out.append((label, name, bytes(img)))
        o += 32
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("gh3", type=Path, help="carpeta de GH3: formato GOD (con Data0000) o extraida (con DATA/)")
    a = ap.parse_args(argv)
    pak, pab = load_global_zone(a.gh3)
    imgs = battle_images(pak, pab)
    if not imgs:
        print("[!] no se encontraron imagenes de batalla en la zona global de GH3")
        return 1
    entries, _last, _ = read_pak(GAME_PAK.read_bytes())
    have = {e.name for e in entries} | {e.fullname for e in entries}
    new = []
    for label, name, img in imgs:
        if name in have:
            print(f"  [!] ya existe en WoR, se omite: {label}")
            continue
        new.append(PakEntry(IMG, 0, name, name, 0, 0, img, 4096))
        have.add(name)
    for old in (MOD / "data" / "pak").glob("ui_shared.pak.xen"):
        old.unlink()   # version anterior de esta herramienta
    dst = MOD / "data" / "pak" / PAK_NAME
    dst.parent.mkdir(parents=True, exist_ok=True)
    # la entrada final de todos los paks de WoR lleva estas claves: con ceros el juego la toma por una imagen
    # mas y se cierra al cargar (sub_826F7390)
    last = PakEntry(0x2CB3EF3B, 0, 0x897ABB4A, 0x6AF98ED1, 0, 0, b"")
    # sin comprimir: los paks nuevos no estan en compress.toc y el juego leeria el CHNK tal cual
    dst.write_bytes(write_pak(new, last=last))
    (MOD / "mod.toml").write_text(
        'name = "Modo batalla: imagenes de Guitar Hero III"\nauthor = "tools/gh3/importar_batalla.py"\n'
        'version = "1"\ntype = "other"\n'
        'description = "Cartas de ataque, HUD y ayuda del modo batalla de GH3 (de tu copia del juego)"\n',
        encoding="utf-8")
    print(f"{len(new)} imagenes de batalla de GH3 -> {dst}")
    for label, _n, img in imgs:
        print(f"  {label.rsplit('/', 1)[-1]}  {struct.unpack_from('>HH', img, 8)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
