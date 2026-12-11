#!/usr/bin/env python3
"""Pasa las canciones instaladas con el formato antiguo a re-wor/mods/songs/<juego>/<cancion>/.

  antes:  mods/_wtde_customs/data/{songs,music}/  y un mod por cancion propia
  ahora:  una carpeta por cancion con su ficha (formato: re-wor/mods/songs/LEEME.md)

    python tools/canciones_a_carpetas.py            dice lo que haria
    python tools/canciones_a_carpetas.py --hacer    mueve los archivos (no copia: tarda segundos)
    python tools/canciones_a_carpetas.py --deshacer lo deja como estaba

No cambia el contenido de ningun archivo ni la lista de canciones (qb.pab y textos se quedan en _wtde_customs/data/pak),
asi que la partida guardada sigue valiendo. Los nombres internos tampoco cambian.
"""
from __future__ import annotations

import argparse
import json
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools" / "gh_suite" / "gh_suite" / "converting" / "wtde2wor")]

import build_customs as B  # noqa: E402
from lista_juego import canciones  # noqa: E402
from qb_io import QbFile  # noqa: E402
from song_package import (AUDIO, MODS, PAK, SONGS, Cancion, carpeta_de, escribe, escribe_estado, genero,  # noqa: E402
                          lee_estado)  # noqa: E402
from wor_pak import read_pak  # noqa: E402
from wt_chart import parse_qs  # noqa: E402

ASSETS = ROOT / "re-wor" / "assets"
LISTA = MODS / "_wtde_customs"
DIARIO = SONGS / "_migracion.json"
M_ALBUM = B.qbkey("album_title")
JUEGOS = {"wt_": "world_tour", "wtde_": "customs"}


def fichas() -> dict[str, dict]:
    """{nombre interno: titulo, artista...} tal como estan ahora en la lista del juego."""
    pak, pab = B._load(LISTA / "data/pak/qb.pak.xen"), B._load(LISTA / "data/pak/qb.pab.xen")
    textos: dict[int, str] = {}
    for e in read_pak(B._load(LISTA / "data/pak/qs.pak.xen"))[0]:
        if e.data[:2] == b"\xff\xfe":
            textos.update(parse_qs(e.data))

    def texto(k) -> str:
        return (textos.get(k) or "").removeprefix(B.BS + "L")

    for f in B._pak_index(pak)[:-1]:
        d = pab[f[1]:f[1] + f[2]]
        it = QbFile(d).find(B.K_PROPS) if B.K_PROPS.to_bytes(4, "big") in d and B.K_LIST.to_bytes(4, "big") in d else None
        if it is not None:
            return {s.get(B.M_NAME).decode("latin-1").lower(): {
                "title": texto(s.get(B.M_TITLE)), "artist": texto(s.get(B.M_ARTIST)), "year": s.get(B.M_YEAR) or 0,
                "duration": s.get(B.M_DURATION) or 0, "game": texto(s.get(M_ALBUM)) if s.get(M_ALBUM) else ""}
                for s in (m.value for m in it.value.members)}
    raise SystemExit("no encuentro la lista de canciones")


def plan(wt: Path | None = None) -> tuple[list[tuple[Cancion, list[tuple[Path, Path]]]], list[str]]:
    """([(cancion, [(origen, destino)])], avisos)"""
    info = fichas()
    nombres = {B.qbkey(n): n for n in info}
    del_disco = set(B.song_list(ASSETS))
    disco_wt = canciones(wt) if wt else {}      # genero y cantante: en la lista instalada llevan los de la plantilla
    out, avisos, usadas = [], [], set()
    for pak in sorted(MODS.glob(f"*/data/songs/*{PAK}")):
        n, mod = pak.name[:-len(PAK)], pak.parents[1]
        if B.qbkey(n) in del_disco:
            avisos.append(f"{mod.name}/{n}: sustituye a una cancion del disco, sigue siendo un mod normal")
            continue
        if B.qbkey(n) not in nombres:
            avisos.append(f"{mod.name}/{n}: no esta en la lista del juego, se deja (moverla reiniciaria la partida)")
            continue
        musica = mod / "data" / "music"
        if any(not (musica / f"{n}{a}").is_file() for a in AUDIO):
            avisos.append(f"{mod.name}/{n}: le falta audio, se deja")
            continue
        meta = {}
        propio = mod != LISTA
        if propio and (mod / "mod.toml").is_file():
            meta = tomllib.loads((mod / "mod.toml").read_text(encoding="utf-8-sig"))
        juego = next((d for p, d in JUEGOS.items() if n.startswith(p)), "customs")
        c = Cancion(n, **info[n], genre=genero(str(meta.get("genre", ""))), description=str(meta.get("description", "")))
        if n.startswith("wt_"):
            de_wt = disco_wt.get(n[3:], {})
            c.genre, c.singer = de_wt.get("genre", ""), de_wt.get("singer", "")
        d = SONGS / juego / carpeta_de(c.title)
        if str(d).lower() in usadas or d.exists():
            d = d.with_name(f"{d.name}_{n}")
        usadas.add(str(d).lower())
        c.dir = d
        if propio:                      # el mod es de esta cancion: se va entero
            archivos = [f for f in sorted(mod.rglob("*")) if f.is_file() and f.name != "mod.toml"]
        else:
            archivos = [pak, *(musica / f"{n}{a}" for a in AUDIO), *sorted(pak.parent.glob(f"{n}*.edfx"))]
        out.append((c, [(f, d / "data" / f.name) for f in archivos]))
    return out, avisos


def mueve(pares: list[tuple[Path, Path]]) -> None:
    """Comprueba todos antes de tocar ninguno. Los que ya esten movidos se saltan (por si se corto a medias)."""
    pares = [(a, b) for a, b in pares if a.exists() or not b.exists()]
    mal = [str(b) for a, b in pares if b.exists()] + [f"no esta {a}" for a, _ in pares if not a.exists()]
    if mal:
        raise SystemExit("no se mueve nada, ya existe o falta: " + "; ".join(mal[:5]))
    for a, b in pares:
        b.parent.mkdir(parents=True, exist_ok=True)
        a.rename(b)


def vacia(d: Path) -> None:
    """Quita las carpetas que se han quedado sin nada."""
    for x in sorted((p for p in d.rglob("*") if p.is_dir()), key=lambda p: -len(p.parts)):
        if not any(x.iterdir()):
            x.rmdir()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--hacer", action="store_true")
    g.add_argument("--deshacer", action="store_true")
    ap.add_argument("--wt", type=Path, help="carpeta DATA de World Tour, para el genero y el cantante de las fichas")
    a = ap.parse_args()
    if a.deshacer:
        d = json.loads(DIARIO.read_text(encoding="utf-8"))
        mueve([(ROOT / y, ROOT / x) for x, y in d["movidos"]])
        for f in d["creados"]:
            (ROOT / f).unlink(missing_ok=True)
        DIARIO.unlink()
        vacia(SONGS)
        print(f"{len(d['movidos'])} archivos devueltos a su sitio")
        return 0

    nuevas, avisos = plan(a.wt)
    for c, pares in nuevas:
        mb = sum(x.stat().st_size for x, _ in pares) / 1e6
        print(f"  {c.dir.relative_to(SONGS).as_posix():60} {c.id:28} {len(pares)} archivos, {mb:.0f} MB")
    for x in avisos:
        print("  ! " + x)
    print(f"{len(nuevas)} canciones")
    if not a.hacer:
        print("no se ha tocado nada: --hacer para moverlas")
        return 0
    if DIARIO.exists():
        raise SystemExit(f"ya hay una migracion hecha ({DIARIO})")

    antes = B.song_list(LISTA)
    orden = {n: i for i, n in enumerate(antes)}
    rel = lambda p: p.relative_to(ROOT).as_posix()   # noqa: E731
    movidos = [(x, y) for _c, pares in nuevas for x, y in pares]
    SONGS.mkdir(parents=True, exist_ok=True)
    mods = sorted({x.relative_to(MODS).parts[0] for x, _ in movidos} - {LISTA.name})
    restos = [(MODS / m / "mod.toml", MODS / "_cache" / "_papelera" / "migracion" / m / "mod.toml") for m in mods]
    movidos += [r for r in restos if r[0].is_file()]
    creados = [c.dir / f"{c.dir.name}.toml" for c, _ in nuevas] + [SONGS / "orden.txt"]
    DIARIO.write_text(json.dumps({"movidos": [(rel(x), rel(y)) for x, y in movidos],
                                  "creados": [rel(x) for x in creados]}, indent=1), encoding="utf-8")
    mueve(movidos)
    for c, _ in nuevas:
        escribe(c)
    # el juego registra en este orden las que falten en su lista (por ejemplo, en otro PC)
    ids = sorted((c.id for c, _ in nuevas), key=lambda n: orden[B.qbkey(n)])
    (SONGS / "orden.txt").write_text(
        "# Orden de las canciones en la lista del juego. No lo cambies: la partida guarda los records en este orden.\n"
        + "\n".join(ids) + "\n", encoding="utf-8", newline="\n")
    estado = lee_estado()
    for f in ("ghwt_state.json", "wtde_state.json"):
        if (LISTA / f).is_file():
            estado.update(json.loads((LISTA / f).read_text()))
    escribe_estado({k: v for k, v in estado.items() if k in set(ids)})
    for m in mods:
        vacia(MODS / m)
        if not any((MODS / m).iterdir()):
            (MODS / m).rmdir()
    vacia(LISTA)
    if B.song_list(LISTA) != antes:
        raise SystemExit("la lista del juego ha cambiado: no deberia pasar")
    print(f"hecho: {len(movidos)} archivos movidos, la lista sigue con {len(antes)} canciones en el mismo orden")
    return 0


if __name__ == "__main__":
    sys.exit(main())
