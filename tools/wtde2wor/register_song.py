"""Mete canciones de mods propios (DE Studio, midi_chart) en la lista de canciones del juego.

El juego solo ve una cancion si esta en gh6_songlist y gh6_songlist_props (qb.pab) con su titulo y artista en los
textos (qs). Se anaden al mod _wtde_customs, que ya lleva esa lista con las customs de GHWT; nunca se quita ni se
reordena nada (las nuevas van al final).

OJO: la partida guarda un registro por cancion de gh6_songlist. Anadir canciones hace que el juego la de por
corrupta y empiece una nueva. Antes de escribir se copia re-wor/user a re-wor/user_backups.

Uso:
  python tools/wtde2wor/register_song.py <mod> [<mod> ...]     (lee nombre, titulo, artista y anio del mod.toml)
"""
from __future__ import annotations

import argparse
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_customs as B  # noqa: E402
from qb_io import QbFile  # noqa: E402
from wor_pak import chnk  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
MODS = ROOT / "re-wor" / "mods"
ASSETS = ROOT / "re-wor" / "assets"
OUT = MODS / "_wtde_customs"


@dataclass
class SongInfo:
    name: str
    title: str
    artist: str
    year: str


def song_info(mod: Path) -> SongInfo:
    paks = sorted((mod / "data" / "songs").glob("*_song.pak.xen"))
    if len(paks) != 1:
        raise SystemExit(f"{mod.name}: se esperaba un *_song.pak.xen, hay {len(paks)}")
    meta = tomllib.loads((mod / "mod.toml").read_text(encoding="utf-8"))
    name = paks[0].name[: -len("_song.pak.xen")].lower()
    for k in ("1", "2", "3", "preview"):
        if not (mod / "data" / "music" / f"{name}_{k}.fsb.xen").exists():
            raise SystemExit(f"{mod.name}: falta data/music/{name}_{k}.fsb.xen (midi_chart.py --musica lo crea)")
    return SongInfo(name, meta.get("name", name), meta.get("artist", ""), str(meta.get("year", "")))


def duration_s(mod: Path, name: str) -> int:
    import struct
    from fsb_crypto import load_key_table, wor_decrypt
    table = load_key_table(str(MODS / "_cache" / "wor_fsb_keys.bin"))
    fsb, _ = wor_decrypt((mod / "data" / "music" / f"{name}_2.fsb.xen").read_bytes(), table)
    samples = struct.unpack_from("<I", fsb, 48 + 32)[0]
    return round(samples / 48000)


def template_entry():
    pak = B._load(ASSETS / "data" / "pak" / "qb.pak.xen")
    pab = B._load(ASSETS / "data" / "pak" / "qb.pab.xen")
    for f in B._pak_index(pak)[:-1]:
        data = pab[f[1]:f[1] + f[2]]
        if B.K_PROPS.to_bytes(4, "big") in data:
            it = QbFile(data).find(B.K_PROPS)
            if it is not None:
                return it.value.get(B.qbkey(B.TEMPLATE))
    raise RuntimeError("no se encontro la entrada de la plantilla en gh6_songlist_props")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mods", nargs="+", help="carpetas de mod (o nombres dentro de re-wor/mods)")
    a = ap.parse_args(argv)
    tmpl = template_entry()
    entries, names, lines = [], [], []
    for m in a.mods:
        mod = Path(m) if Path(m).is_dir() else MODS / m
        info = song_info(mod)
        st, ln = B.props_entry(tmpl, info.name, info, duration_s(mod, info.name))
        entries.append(st)
        names.append(info.name)
        lines += ln
        print(f"  {info.name}: {info.title} - {info.artist} ({info.year})")
    base = B.pak_base(OUT, ASSETS, "qb.pab.xen")
    before = B.song_list(base)
    B.guard_song_list(ROOT, base, names, "canciones_mods")
    qb_pak, qb_pab = B.patch_qb_pab(base, entries, names)
    (OUT / "data" / "pak").mkdir(parents=True, exist_ok=True)
    (OUT / "data" / "pak" / "qb.pak.xen").write_bytes(chnk(qb_pak))
    (OUT / "data" / "pak" / "qb.pab.xen").write_bytes(chnk(qb_pab))
    for f in B.QS_FILES:
        p = B.pak_base(OUT, ASSETS, f) / "data" / "pak" / f
        if p.exists():
            (OUT / "data" / "pak" / f).write_bytes(B.patch_qs(p, lines))
    after = B.song_list(OUT)
    if after[:len(before)] != before:
        raise SystemExit("la lista cambio de orden: no deberia pasar")
    print(f"lista: {len(before)} -> {len(after)} canciones")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
