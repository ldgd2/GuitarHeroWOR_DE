#!/usr/bin/env python3
"""Convierte las canciones de Guitar Hero 5 o Band Hero (Xbox 360, ya extraido) a Warriors of Rock DE.

    python tools/convert_gh5.py --src "RUTA/Guitar Hero 5/data"

Cada cancion queda en re-wor/mods/songs/<juego>/<cancion>/ (formato: re-wor/mods/songs/LEEME.md). Todo se prepara en una
carpeta aparte y solo se pone en su sitio cuando estan todas bien: el juego ve la lista cambiada una sola vez (cada cambio
hace que empiece una partida nueva; antes guarda la que habia en user_backups).
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "tools" / "gh_suite"))
import gh_suite  # noqa: E402,F401  (pone las carpetas de modulos en sys.path)

import gh5_song  # noqa: E402
from build_customs import plantilla_pak, source_hash  # noqa: E402
from fsb_crypto import load_key_table  # noqa: E402
from song_package import (Cancion, SONGS, busca, carpeta, carpeta_de, escribe_estado, lee_estado, motivo_editada,  # noqa: E402
                          repetida)

JUEGOS = {"gh5_songlist_props": ("gh5", "Guitar Hero 5", "guitar_hero_5"),
          "gh5_1_disc_songlist_props": ("bh", "Band Hero", "band_hero")}


def juego_abierto() -> bool:
    r = subprocess.run(["tasklist"], capture_output=True, text=True, errors="ignore").stdout if sys.platform == "win32" else ""
    return "guitar hero" in r.lower()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("canciones", nargs="*", help="solo estas (duhast...); por defecto, todas")
    ap.add_argument("--src", required=True, help="carpeta data del juego")
    ap.add_argument("--out", default=str(SONGS))
    ap.add_argument("--assets", default=str(ROOT / "re-wor" / "assets"))
    ap.add_argument("--keys", default=str(ROOT / "re-wor" / "mods" / "_cache" / "wor_fsb_keys.bin"))
    ap.add_argument("--force", action="store_true", help="convertir otra vez, tambien las editadas en DE Studio")
    ap.add_argument("--preparar", action="store_true", help="dejarlas en mods/_cache, sin ponerlas en su sitio")
    a = ap.parse_args()
    out, assets = Path(a.out), Path(a.assets)

    lista = gh5_song.canciones(Path(a.src))
    prefijo, nombre, dir_juego = JUEGOS[gh5_song.lista_de(Path(a.src))]
    pedidas = {c.lower().removeprefix(f"{prefijo}_") for c in a.canciones}
    if falta := pedidas - set(lista):
        ap.error(f"no estan en {nombre}: {', '.join(sorted(falta))}")
    orden = [n for n in lista if not pedidas or n in pedidas]
    tmp = out.parent / "_cache" / f"preparando_{dir_juego}"     # fuera de songs: ni el juego ni las herramientas las ven
    print(f"{nombre}: {len(orden)} canciones -> {out / dir_juego}")

    molde, table, disco = plantilla_pak(assets), load_key_table(a.keys), gh5_song.AnimDisco(Path(a.src))
    estado, hechas, mal, vistas = lee_estado(out), {}, 0, set()
    for i, n in enumerate(orden, 1):
        (s, ficha), ident, t0 = lista[n], f"{prefijo}_{n}", time.time()
        cab = f"  [{i:2}/{len(orden)}] {ficha['title']} - {ficha['artist']}"
        h, ya = source_hash(s), busca(ident, out)
        if ya and not a.force:
            motivo = "ya convertida" if estado.get(ident) == h else motivo_editada(ident, ya.pak)
            if motivo:
                print(f"{cab}: {motivo}")
                continue
        c = Cancion(ident, **ficha, game=nombre)
        base = carpeta_de(c.title)
        c.dir = tmp / (base if base not in vistas else f"{base}_{ident}")
        vistas.add(base)
        lista_para = c.dir / "origen.txt"           # si se corta a medias, se sigue por donde iba
        if lista_para.is_file() and lista_para.read_text() == h and not c.falta():
            hechas[ident] = (c, h)
            print(f"{cab}: preparada")
            continue
        try:
            inf = gh5_song.convierte(s, c, molde, assets, table, disco)
            lista_para.write_text(h)
        except Exception as ex:  # noqa: BLE001 - una cancion rota no impide las demas
            mal += 1
            print(f"{cab}: ERROR {ex!r}")
            continue
        hechas[ident] = (c, h)
        otra = repetida(c.title, c.artist, ident, out)
        print(f"{cab}: {time.time() - t0:.1f} s, {inf['clips']}/{inf['clips_llamados']} clips, {inf['bucles']} bucles, "
              f"{inf['ska']} animaciones ({inf.get('de_otro_pak', 0)} de otro archivo); sin .ska {inf['sin_ska']}, eventos fuera {inf['eventos_fuera']}, cortes fuera {inf['cortes_fuera']}, "
              f"volumen: {inf['volumen']}" + (f"; OJO: tambien esta en {otra.dir.parent.name}/{otra.dir.name}" if otra else ""),
              flush=True)
    print(f"{len(hechas)} preparadas, {mal} con error")
    if mal or a.preparar or not hechas:
        return 1 if mal else 0
    if juego_abierto():
        print("El juego esta abierto: cierralo y repite la orden para ponerlas en su sitio.")
        return 1
    for ident, (c, h) in hechas.items():
        destino = carpeta(ident, dir_juego, c.title, out)
        (c.dir / "origen.txt").unlink()
        destino.parent.mkdir(parents=True, exist_ok=True)
        if destino.exists():
            for p in c.data.iterdir():
                p.replace(destino / "data" / p.name)
        else:
            (c.dir / f"{c.dir.name}.toml").rename(c.dir / f"{destino.name}.toml")
            c.dir.rename(destino)
        estado[ident] = h
        escribe_estado(estado, out)
    print(f"{len(hechas)} canciones puestas. El juego las anade a su lista al arrancar.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
