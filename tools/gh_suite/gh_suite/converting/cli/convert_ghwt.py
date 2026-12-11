#!/usr/bin/env python3
"""Convierte las canciones de un juego de la familia de World Tour (Xbox 360, ya extraido) a Warriors of Rock DE.

    python tools/convert_ghwt.py --src "RUTA/DATA"

Vale para World Tour, Metallica, Smash Hits y Van Halen: el juego se reconoce solo y los titulos salen de su propia
lista. Cada cancion queda en su carpeta, re-wor/mods/songs/<juego>/<cancion>/ (formato: re-wor/mods/songs/LEEME.md).

No toca la lista del juego: las canciones nuevas las anade el propio juego al arrancar. OJO: con la lista cambiada, la
partida guardada empieza de cero (el juego la copia antes en user_backups).
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools" / "gh_suite" / "gh_suite" / "converting" / "wtde2wor"), str(ROOT / "tools" / "wt_ui")]

import anim_origen  # noqa: E402
import juego as familia  # noqa: E402
import lista_juego  # noqa: E402
from build_customs import convierte, plantilla_pak, source_hash  # noqa: E402
from fsb_crypto import load_key_table  # noqa: E402
from ghwt_metadata import GHWT_SONGS  # noqa: E402
from song_package import (Cancion, SONGS, busca, carpeta, escribe_estado, lee_estado, motivo_editada, repetida)  # noqa: E402
from wt_song import find_songs  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("canciones", nargs="*", help="solo estas (beatit, barracuda...); por defecto, todas")
    ap.add_argument("--src", default=os.environ.get("GHWT_DATA"), help="carpeta DATA del juego")
    ap.add_argument("--out", default=str(SONGS), help="carpeta de canciones (por defecto re-wor/mods/songs)")
    ap.add_argument("--assets", default=str(ROOT / "re-wor" / "assets"))
    ap.add_argument("--keys", default=str(ROOT / "re-wor" / "mods" / "_cache" / "wor_fsb_keys.bin"))
    ap.add_argument("--force", action="store_true", help="convertir otra vez, tambien las editadas en DE Studio")
    ap.add_argument("--limit", type=int, default=0, help="como mucho N canciones (para pruebas)")
    a = ap.parse_args()
    if not a.src:
        ap.error("falta la carpeta DATA del juego: --src RUTA")
    src, out, assets = Path(a.src), Path(a.out), Path(a.assets)

    ficha = familia.ficha(familia.reconoce(src))
    prefijo, nombre_juego, dir_juego = ficha["prefijo"].lower(), ficha["nombre"], ficha["id"]
    lista = lista_juego.canciones(src)
    if prefijo == "wt":                 # titulos con mayusculas y minusculas (en el disco van todos en mayusculas)
        lista = {k: {**v, **GHWT_SONGS.get(k, {})} for k, v in lista.items()}
    pedidas = {c.lower().removeprefix(f"{prefijo}_") for c in a.canciones}
    songs = {}
    for s in find_songs(src):
        n = s.name.lower().strip()
        if n in lista and (not pedidas or n in pedidas):
            songs.setdefault(n, s)
    orden = sorted(songs)[: a.limit or None]
    print(f"{nombre_juego}: {len(orden)} canciones -> {out / dir_juego}")

    origen, molde, table = anim_origen.asegura(src), plantilla_pak(assets), load_key_table(a.keys)
    estado, mal = lee_estado(out), 0
    for i, n in enumerate(orden, 1):
        s, ident, t0 = songs[n], f"{prefijo}_{n}", time.time()
        cab = f"  [{i:2}/{len(orden)}] {lista[n]['title']} - {lista[n]['artist']}"
        h, ya = source_hash(s), busca(ident, out)
        if ya and not a.force:
            motivo = "ya convertida" if estado.get(ident) == h else motivo_editada(ident, ya.pak)
            if motivo:
                print(f"{cab}: {motivo}")
                continue
        otra = None if ya or n in pedidas else repetida(lista[n]["title"], lista[n].get("artist", ""), ident, out)
        if otra:
            print(f"{cab}: ya esta en {otra.dir.parent.name}/{otra.dir.name} (pidela por su nombre, {n}, para tener las dos)")
            continue
        c = ya or Cancion(ident, **lista[n], game=nombre_juego, dir=carpeta(ident, dir_juego, lista[n]["title"], out))
        try:
            convierte(s, c, molde, assets, table, origen)
        except Exception as ex:  # noqa: BLE001 - una cancion rota no impide las demas
            mal += 1
            print(f"{cab}: ERROR {ex!r}")
            continue
        estado[ident] = h
        escribe_estado(estado, out)
        print(f"{cab}: {time.time() - t0:.1f} s")
    print(f"{len(orden) - mal} canciones bien, {mal} con error. El juego las anade a su lista al arrancar.")
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
