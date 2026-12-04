"""Canciones disponibles y su archivo: las editables (re-wor/mods/songs/<juego>/<cancion> y los mods con data/songs) y las
del juego base (solo lectura)."""
from __future__ import annotations

from pathlib import Path

from ..core import paths
from song_package import PAK, Cancion, busca, es_paquete, lee, paks
from wor_pak import dechnk, read_pak


def _mod_toml(mod_dir: Path) -> dict:
    meta = {}
    toml = mod_dir / "mod.toml"
    if toml.exists():
        for line in toml.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                meta[k.strip()] = v.strip().strip('"').strip("'")
    return meta


def song_meta(pak: Path) -> dict:
    """Titulo, artista, anio, genero y carpeta de una cancion de mods/."""
    name = pak.name[:-len(PAK)]
    if es_paquete(pak):
        try:
            c = lee(pak.parents[1])
        except Exception:       # ficha rota o a medio escribir: la cancion se puede abrir igual
            c = Cancion(name, name)
        return {"mod": pak.parents[2].name, "title": c.title or name, "artist": c.artist,
                "year": str(c.year or ""), "genre": c.genre}
    mod = pak.parents[2]
    meta = _mod_toml(mod)
    return {"mod": mod.name, "title": meta.get("name") or name, "artist": meta.get("artist") or meta.get("author") or "",
            "year": meta.get("year") or "", "genre": meta.get("genre") or ""}


def list_songs() -> list[dict]:
    out = []
    for f in paks(paths.MODS):
        meta = song_meta(f)
        folder = "songs" if es_paquete(f) else meta["mod"]
        out.append({"id": f"mod:{folder}/{f.name}", "name": f.name[:-len(PAK)], "editable": True, **meta})
    for f in sorted((paths.ASSETS / "songs").glob("*_song.pak.xen")):
        n = f.name[:-13]
        if n.lower().startswith("debug"):
            continue
        out.append({"id": f"base:{f.name}", "mod": "(juego base)", "name": n, "title": n, "artist": "", "editable": False})
    return out


def same_song(a: str | None, b: str | None) -> bool:
    """Si dos id son la misma cancion: los proyectos guardados antes de las canciones en carpeta llevan el id antiguo
    (mod:_wtde_customs/...)."""
    if not a or not b or a == b:
        return a == b
    (ka, _, ra), (kb, _, rb) = a.partition(":"), b.partition(":")
    return ka == kb == "mod" and ra.partition("/")[2].lower() == rb.partition("/")[2].lower()


def song_path(song_id: str) -> Path:
    kind, sep, rest = song_id.partition(":")
    if not sep:
        raise ValueError("id de cancion no valido")
    if kind == "mod":
        mod, _, fname = rest.partition("/")
        p = paths.MODS / mod / "data" / "songs" / fname
        if not p.is_file() and fname.endswith(PAK) and not any(x in fname for x in "/\\*?["):
            c = busca(fname[:-len(PAK)], paths.MODS / "songs")     # cancion en carpeta (o id de antes de moverla)
            p = c.pak if c else p
    elif kind == "base":
        p = paths.ASSETS / "songs" / rest
    else:
        raise ValueError(song_id)
    p = p.resolve()
    if not (p.is_relative_to(paths.MODS.resolve()) or p.is_relative_to(paths.ASSETS.resolve())):
        raise ValueError("ruta fuera del juego")
    return p


def load_pak(p: Path):
    """(entradas, entrada .last, offset del primer dato, comprimido)"""
    raw = p.read_bytes()
    compressed = raw[:4] == b"CHNK"
    ents, last, first = read_pak(dechnk(raw) if compressed else raw)
    return ents, last, first, compressed
