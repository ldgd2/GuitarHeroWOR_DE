#!/usr/bin/env python3
"""
tools/port_ghwt_assets.py
Copia los escenarios (venues) y personajes famosos (talent) de TU copia de Guitar Hero: World Tour a un mod
de re-wor (re-wor/mods/_ghwt_disco). No toca re-wor/assets: el juego base queda como sale de la ISO.

Despues, tools/universal_mod_converter.py los registra en el juego (escenarios siempre, personajes con
--personajes).

Uso:  python tools/port_ghwt_assets.py --src "RUTA/DATA"   (o la variable de entorno GHWT_DATA)
      --dst cambia la carpeta data de destino (por defecto re-wor/mods/_ghwt_disco/data)

No se copian el publico (crowd_ped_*) ni las highways de WT: tienen el mismo nombre que archivos de WoR y
los reemplazarian.
"""

import argparse
import os
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MOD_DIR = REPO_ROOT / "re-wor" / "mods" / "_ghwt_disco"

VENUES = [
    ("z_ballpark", "AT&T Park (San Francisco)"),
    ("z_bayou", "Swamp Shack (Louisiana Bayou)"),
    ("z_castle", "Willamette Valley (Oregon)"),
    ("z_cathedral", "Cathedral (Pacific Coliseum)"),
    ("z_diner", "Route 66 Diner"),
    ("z_fairgrounds", "State Fairgrounds (Kentucky)"),
    ("z_frathouse", "Phi Psi Kappa Frat House"),
    ("z_garage", "Jimi's Garage"),
    ("z_goth", "Vlad's Castle (Frankfurt)"),
    ("z_harbor", "Hong Kong Harbor"),
    ("z_hob", "House of Blues (Chicago)"),
    ("z_hotel", "Sunset Strip Hotel"),
    ("z_metalfest", "Rock Fest (Nurburgring)"),
    ("z_military", "Aircraft Carrier (Pacific)"),
    ("z_newyork", "Times Square (New York)"),
    ("z_pub", "O'Connell's Corner Pub (Dublin)"),
    ("z_recordstore", "Rock Science Record Store"),
    ("z_tool", "Tool Center"),
]

# El Skeleton no: WoR ya tiene el suyo (models/talent/skeleton en cas_pieces).
CHARACTERS = [
    "billy",
    "hayleywilliams",
    "jimi",
    "ozzy",
    "rockbot",
    "sting",
    "tednugent",
    "travisbarker",
    "zakkwylde",
]


def find_ci(folder: Path, name: str) -> Path | None:
    """Archivo o carpeta por nombre sin distinguir mayusculas (los discos vienen en MAYUSCULAS o no)."""
    if not folder.is_dir():
        return None
    low = name.lower()
    return next((p for p in folder.iterdir() if p.name.lower() == low), None)


def sub(root: Path, *parts: str) -> Path | None:
    cur = root
    for p in parts:
        cur = find_ci(cur, p)
        if cur is None:
            return None
    return cur


def copy(src: Path, dst: Path) -> bool:
    if dst.exists() and dst.stat().st_size == src.stat().st_size and int(dst.stat().st_mtime) == int(src.stat().st_mtime):
        return False
    shutil.copy2(src, dst)
    return True


def port_venues(ghwt: Path, dst_data: Path) -> None:
    src_zones = sub(ghwt, "COMPRESSED", "ZONES") or sub(ghwt, "ZONES")
    dst_zones = dst_data / "zones"
    dst_zones.mkdir(parents=True, exist_ok=True)
    print("=== ESCENARIOS (VENUES) DE GHWT ===")
    found = 0
    for vname, title in VENUES:
        src = find_ci(src_zones, f"{vname}.pak.xen") if src_zones else None
        if src is None:
            print(f"  [-] No encontrado: {vname}.pak.xen")
            continue
        new = copy(src, dst_zones / f"{vname}.pak.xen")
        print(f"  [{'+' if new else '='}] {vname}.pak.xen ({src.stat().st_size / 1048576:.1f} MB) -> {title}")
        found += 1
    print(f"Escenarios: {found}/{len(VENUES)}\n")


def port_characters(ghwt: Path, dst_data: Path) -> None:
    src_talent = sub(ghwt, "COMPRESSED", "MODELS", "TALENT") or sub(ghwt, "MODELS", "TALENT")
    dst_talent = dst_data / "models" / "talent"
    dst_talent.mkdir(parents=True, exist_ok=True)
    print("=== PERSONAJES (TALENT) DE GHWT ===")
    n = 0
    for cname in CHARACTERS:
        for ext in (".skin.xen", ".tex.xen"):
            src = find_ci(src_talent, f"{cname}{ext}") if src_talent else None
            if src is None:
                print(f"  [-] No encontrado: {cname}{ext}")
                continue
            new = copy(src, dst_talent / f"{cname}{ext}")
            print(f"  [{'+' if new else '='}] {cname}{ext} ({src.stat().st_size / 1024:.0f} KB)")
            n += 1
    print(f"Archivos de personajes: {n}\n")


def main() -> None:
    ap = argparse.ArgumentParser(description="Copia escenarios y personajes de GHWT a un mod de re-wor")
    ap.add_argument("--src", default=os.environ.get("GHWT_DATA"),
                    help="carpeta DATA de tu copia de GHWT (o la variable de entorno GHWT_DATA)")
    ap.add_argument("--dst", default=str(MOD_DIR / "data"),
                    help="carpeta data de destino (por defecto re-wor/mods/_ghwt_disco/data)")
    args = ap.parse_args()
    if not args.src:
        ap.error("falta la carpeta DATA de GHWT: --src RUTA o la variable de entorno GHWT_DATA")
    ghwt, dst = Path(args.src), Path(args.dst)
    if not ghwt.is_dir():
        ap.error(f"no existe {ghwt}")
    port_venues(ghwt, dst)
    port_characters(ghwt, dst)
    if dst == MOD_DIR / "data":
        (MOD_DIR / "mod.toml").write_text(
            'name = "GHWT: escenarios y personajes del disco"\nauthor = "port_ghwt_assets"\nversion = "2"\n'
            'type = "other"\ndescription = "Escenarios y personajes de tu Guitar Hero World Tour"\n',
            encoding="utf-8")
    print("Hecho. Ahora: python tools/universal_mod_converter.py (registra los escenarios en el juego)")


if __name__ == "__main__":
    main()
