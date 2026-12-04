#!/usr/bin/env python3
"""Extrae a re-wor/ani/<juego>/ toda la animacion de World Tour, Metallica, Smash Hits o Van Halen (Xbox 360, ya extraido).

    python tools/extraer_anim.py --src "RUTA/DATA"

El conversor de canciones la usa para saber que musico hace cada movimiento, con que brazos y con que camaras."""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "wtde2wor"))
import anim_origen  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default=os.environ.get("GHWT_DATA"), help="carpeta DATA del juego")
    ap.add_argument("--dest", help="carpeta de salida (por defecto re-wor/ani/<juego>)")
    a = ap.parse_args()
    if not a.src:
        ap.error("falta la carpeta DATA del juego: --src RUTA")
    anim_origen.extrae(Path(a.src), Path(a.dest) if a.dest else None)
