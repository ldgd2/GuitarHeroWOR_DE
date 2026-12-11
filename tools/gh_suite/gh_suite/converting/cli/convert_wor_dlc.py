"""DLC oficiales de Warriors of Rock -> canciones en carpeta (re-wor/mods/songs/GH_WOR_DLC).

  python tools/convert_wor_dlc.py CARPETA [CARPETA...] [--quitar]

CARPETA: donde estan los archivos de los paquetes (adlcNNN_*.fsb.xen, bdlcNNN_song.pak.xen y cdlNNN_text.pak.xen), tambien
en subcarpetas. El audio y las notas son los del DLC sin tocar; los titulos y demas datos salen de los paquetes de texto.

Los archivos se enlazan (no ocupan mas disco) o, si no se puede, se copian. --quitar borra los del DLC al terminar.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
sys.path[:0] = [str(ROOT / "tools" / "gh_suite" / "gh_suite" / "converting" / "wtde2wor")]

import song_package as P  # noqa: E402
from qb_io import QbFile, QbStruct  # noqa: E402
from wor_pak import dechnk, read_pak  # noqa: E402
from wt_chart import qbkey  # noqa: E402

JUEGO, CARPETA = "GH WOR DLC", "GH_WOR_DLC"
PARTES = ("guitar", "bass", "vocals", "drums", "band")
GENEROS = {qbkey(g): g for g in P.GENEROS}


def fichas(textos: list[Path]) -> dict[str, dict]:
    """id -> datos de la lista. Los paquetes nuevos traen tambien las canciones de los anteriores."""
    out: dict[str, dict] = {}
    for pak in textos:
        frases: dict[int, str] = {}
        listas: list[QbStruct] = []
        for e in read_pak(dechnk(pak.read_bytes()))[0]:
            if e.type == qbkey(".qs.en"):
                for k, t in re.findall(r'^([0-9a-f]{1,8}) "(.*)"$', e.data.decode("utf-16"), re.M):
                    frases[int(k, 16)] = t.removeprefix("\\L").replace('\\"', '"')
            elif e.type == qbkey(".qb"):
                listas += [i.value for i in QbFile(e.data).items
                           if i.name == qbkey("gh6_dlc_songlist_props") and isinstance(i.value, QbStruct)]
        for s in listas:
            for m in s.members:
                v = m.value
                nombre = v.get(qbkey("name"))
                ident = (nombre.decode() if isinstance(nombre, bytes) else nombre).lower()
                titulo = frases.get(v.get(qbkey("title")))
                if not titulo:
                    continue
                out[ident] = dict(
                    title=titulo, artist=frases.get(v.get(qbkey("artist")), ""), year=v.get(qbkey("year")) or 0,
                    duration=v.get(qbkey("duration")) or 0, genre=GENEROS.get(v.get(qbkey("genre")), ""),
                    singer={qbkey("male"): "male", qbkey("female"): "female"}.get(v.get(qbkey("singer")), ""),
                    difficulty={p: v.get(qbkey(p + "_difficulty_rating")) for p in PARTES
                                if v.get(qbkey(p + "_difficulty_rating"))})
    return out


def enlaza(org: Path, dst: Path) -> None:
    if dst.exists():
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(org, dst)
    except OSError:
        shutil.copy2(org, dst)


def convierte(carpetas: list[Path], songs: Path = P.SONGS, quitar: bool = False, log=print) -> int:
    todos = sorted(p for c in carpetas for p in c.rglob("*.pak.xen")) + sorted(p for c in carpetas for p in c.rglob("*.fsb.xen"))
    por_nombre = {p.name.lower(): p for p in todos}
    datos = fichas(sorted((p for p in todos if re.fullmatch(r"cdl\d+_text\.pak\.xen", p.name.lower())),
                          key=lambda p: int(re.search(r"\d+", p.name)[0])))
    hechas = 0
    for n in sorted(por_nombre):
        if not (m := re.fullmatch(r"b(dlc\d+)_song\.pak\.xen", n)):
            continue
        i = m[1]
        archivos = {P.PAK: por_nombre[n]} | {a: por_nombre.get(f"a{i}{a}") for a in P.AUDIO}
        if i not in datos or None in archivos.values():
            log(f"  {i}: " + ("sin ficha en los paquetes de texto" if i not in datos else "le falta audio"))
            continue
        c = P.Cancion(id=i, game=JUEGO, dir=P.carpeta(i, CARPETA, datos[i]["title"], songs), **datos[i])
        for a, org in archivos.items():
            enlaza(org, c.data / (i + a))
        P.escribe(c)
        hechas += 1
        if quitar:
            for org in archivos.values():
                org.unlink()
    log(f"{hechas} canciones en {songs / CARPETA}")
    return hechas


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("carpetas", nargs="+", type=Path)
    ap.add_argument("--quitar", action="store_true")
    a = ap.parse_args()
    sys.exit(0 if convierte(a.carpetas, quitar=a.quitar) else 1)
