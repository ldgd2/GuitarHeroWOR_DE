#!/usr/bin/env python3
"""Entradas de famosos de otros juegos en las canciones de WoR (valen en cualquier escenario).

    python tools/gh_suite/gh_suite/converting/cli/entradas.py extraer            saca las de los discos a mods/entradas
    python tools/gh_suite/gh_suite/converting/cli/entradas.py aplicar            cada una en sus canciones originales
    python tools/gh_suite/gh_suite/converting/cli/entradas.py aplicar --cancion wt_mrcrowley --entrada gh5/johnny_cash
    python tools/gh_suite/gh_suite/converting/cli/entradas.py quitar --cancion wt_mrcrowley

La entrada va dentro del pak de la cancion; el juego la reproduce antes de empezar (re-wor/qb/entradas.q; se apaga con
re_entradas = 0). Ver re-wor/mods/entradas/LEEME.md.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "tools" / "gh_suite"))
import gh_suite  # noqa: E402,F401
from gh_suite.formats.animation import entradas as E  # noqa: E402

GH = Path.home() / "Downloads" / "GH"
DISCOS = {"wt": "Guitar Hero - World Tour", "gh5": "Guitar Hero 5", "bh": "Band Hero"}
PREFIJO = {"wt": "wt_", "gh5": "gh5_", "bh": "bh_"}
SONGS = ROOT / "re-wor" / "mods" / "songs"
DESTINO = ROOT / "re-wor" / "mods" / "entradas"


def canciones() -> dict[str, Path]:
    """{id: pak} de las canciones instaladas"""
    out = {}
    for t in SONGS.glob("*/*/*.toml"):
        try:
            ident = tomllib.loads(t.read_text(encoding="utf-8")).get("id")
        except Exception:  # noqa: BLE001
            continue
        pak = next(iter((t.parent / "data").glob("*_song.pak.xen")), None)
        if ident and pak:
            out[ident] = pak
    return out


def juego_abierto() -> bool:
    r = subprocess.run(["tasklist"], capture_output=True, text=True, errors="ignore").stdout if sys.platform == "win32" else ""
    return "guitar hero" in r.lower()


def extraer(juegos: list[str], discos: Path) -> int:
    instaladas = canciones()
    for j in juegos:
        nombres = {E.qbkey(i.removeprefix(PREFIJO[j])): i for i in instaladas if i.startswith(PREFIJO[j])}
        for e in E.extrae(discos / DISCOS[j], j, nombres):
            d = E.guarda(e, DESTINO)
            print(f"  {j}/{e.nombre}: {e.tiempo / 1000:.1f} s, {len(e.anims)} animaciones, canciones {', '.join(e.canciones)}"
                  + (f"; FALTAN {len(e.faltan)} animaciones" if e.faltan else ""))
    return 0


def aplicar(cancion: str | None, entrada: str | None) -> int:
    if juego_abierto():
        print("El juego esta abierto: cierralo antes (cambia el pak de la cancion).")
        return 1
    instaladas = canciones()
    trabajos = []
    if cancion:
        if cancion not in instaladas:
            print(f"no esta instalada: {cancion}")
            return 1
        trabajos.append((cancion, DESTINO / entrada if entrada else None))
    else:
        for t in sorted(DESTINO.glob("*/*/entrada.toml")):
            for c in tomllib.loads(t.read_text(encoding="utf-8")).get("canciones", []):
                if c in instaladas:
                    trabajos.append((c, t.parent))
    for c, d in trabajos:
        cambio = E.aplica(instaladas[c], d)
        quien = f"{d.parent.name}/{d.name}" if d else "sin entrada"
        print(f"  {c}: {quien}" + ("" if cambio else " (ya estaba)"))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    x = sub.add_parser("extraer")
    x.add_argument("--juegos", nargs="*", default=list(DISCOS))
    x.add_argument("--discos", default=str(GH))
    a = sub.add_parser("aplicar")
    a.add_argument("--cancion")
    a.add_argument("--entrada", help="juego/nombre, p. ej. wt/ozzy")
    q = sub.add_parser("quitar")
    q.add_argument("--cancion", required=True)
    ar = ap.parse_args()
    if ar.orden == "extraer":
        return extraer(ar.juegos, Path(ar.discos))
    if ar.orden == "aplicar":
        if ar.cancion and not ar.entrada:
            ap.error("--cancion necesita --entrada")
        return aplicar(ar.cancion, ar.entrada)
    return aplicar(ar.cancion, None)


if __name__ == "__main__":
    sys.exit(main())
