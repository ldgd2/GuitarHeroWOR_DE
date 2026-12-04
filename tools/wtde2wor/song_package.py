"""Canciones en carpeta: re-wor/mods/songs/<juego>/<cancion>/ (formato en re-wor/mods/songs/LEEME.md).

Lo escriben los conversores y lo lee el juego al arrancar (re-wor/src/mods/song_packages.cpp), que registra el mismo la
lista y los textos: aqui nunca se toca qb.pab ni la partida.
"""
from __future__ import annotations

import json
import os
import re
import tomllib
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODS = ROOT / "re-wor" / "mods"
SONGS = MODS / "songs"
FORMATO = 1
AUDIO = ("_1.fsb.xen", "_2.fsb.xen", "_3.fsb.xen", "_preview.fsb.xen")
PAK = "_song.pak.xen"
# Generos que tiene WoR (tambien en re-wor/src/mods/song_packages.cpp) y a cual van los de otros juegos
GENEROS = ("modern rock", "classic rock", "metal", "alternative", "grunge", "speed metal", "nu metal", "death metal",
           "hard rock", "southern rock", "rock", "blues rock", "pop rock", "punk", "indie rock", "pop punk", "glam rock",
           "prog rock", "industrial")
PARECIDO = {"black metal": "nu metal", "heavy metal": "metal", "pop": "pop rock", "goth": "alternative"}


def genero(s: str) -> str:
    """El genero de WoR que corresponde, o vacio si no hay ninguno parecido (se queda el de la plantilla)."""
    s = s.strip().lower()
    s = PARECIDO.get(s, s)
    return s if s in GENEROS else ""


def carpeta_de(titulo: str) -> str:
    """Nombre de carpeta: minusculas, numeros y _."""
    t = unicodedata.normalize("NFKD", titulo.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", t.replace("'", "")).strip("_") or "cancion"


@dataclass
class Cancion:
    """La ficha de una cancion y donde estan sus archivos."""
    id: str
    title: str
    artist: str = ""
    year: int = 0
    duration: int = 0                   # segundos
    game: str = ""                      # grupo en la lista ("Guitar Hero World Tour"); vacio = sin grupo propio
    genre: str = ""
    singer: str = ""
    author: str = ""                    # quien hizo el mod o el chart
    description: str = ""
    difficulty: dict[str, int] = field(default_factory=dict)
    dir: Path | None = None

    @property
    def data(self) -> Path:
        return self.dir / "data"

    @property
    def pak(self) -> Path:
        return self.data / f"{self.id}{PAK}"

    def falta(self) -> list[str]:
        return [n for n in (PAK, *AUDIO) if not (self.data / f"{self.id}{n}").is_file()]


def _texto(v) -> str:
    if isinstance(v, int):
        return str(v)
    s = str(v).replace("\\", "\\\\").replace('"', '\\"')
    return '"' + re.sub(r"[\x00-\x1f\x7f]", " ", s) + '"'


def escribe(c: Cancion) -> Path:
    """<cancion>.toml en c.dir."""
    if not re.fullmatch(r"[a-z0-9_]+", c.id):
        raise ValueError(f"id no valido: {c.id!r} (minusculas sin acentos, numeros y _)")
    lineas = [f"format = {FORMATO}", f"id = {_texto(c.id)}"]
    for k in ("title", "artist", "year", "duration", "game", "genre", "singer", "author", "description"):
        v = getattr(c, k)
        if v or k in ("title", "artist"):
            lineas.append(f"{k} = {_texto(v)}")
    if c.difficulty:
        lineas += ["", "[difficulty]", *(f"{k} = {int(v)}" for k, v in c.difficulty.items())]
    c.dir.mkdir(parents=True, exist_ok=True)
    p = c.dir / f"{c.dir.name}.toml"
    tmp = p.with_suffix(".tmp")
    tmp.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    os.replace(tmp, p)
    return p


def lee(d: Path) -> Cancion:
    toml = d / f"{d.name}.toml"
    if not toml.is_file():
        toml = next(iter(sorted(d.glob("*.toml"))), toml)
    t = tomllib.loads(toml.read_text(encoding="utf-8-sig"))
    campos = {k: t[k] for k in ("id", "title", "artist", "year", "duration", "game", "genre", "singer", "author",
                                "description") if k in t}
    return Cancion(**campos, difficulty=dict(t.get("difficulty", {})), dir=d)


def todas(songs: Path = SONGS) -> list[Cancion]:
    out = []
    for toml in sorted(songs.glob("*/*/*.toml")):
        d = toml.parent
        if d.name.startswith("_") or d.parent.name.startswith("_") or any(c.dir == d for c in out[-1:]):
            continue
        try:
            out.append(lee(d))
        except (tomllib.TOMLDecodeError, TypeError, OSError) as e:
            print(f"  ! {d}: {e}")
    return out


def busca(ident: str, songs: Path = SONGS) -> Cancion | None:
    """Por id (el nombre de sus archivos)."""
    pak = next(iter(songs.glob(f"*/*/data/{ident}{PAK}")), None)
    return lee(pak.parents[1]) if pak else None


def _clave(titulo: str, artista: str) -> tuple[str, str]:
    def solo(s: str) -> str:
        return re.sub(r"^the_|_", "", carpeta_de(re.sub(r"[(\[].*?[)\]]", "", s).replace("&", " and ")))
    return solo(titulo), solo(artista)


def repetida(titulo: str, artista: str, ident: str, songs: Path = SONGS) -> Cancion | None:
    """La misma cancion (titulo y artista) ya instalada con otro id, p. ej. una custom y la de Smash Hits."""
    k = _clave(titulo, artista)
    return next((c for c in todas(songs) if c.id != ident and _clave(c.title, c.artist) == k), None)


def carpeta(ident: str, juego: str, titulo: str, songs: Path = SONGS) -> Path:
    """Donde va una cancion: donde ya este (aunque la hayan renombrado) o songs/<juego>/<titulo>."""
    ya = busca(ident, songs)
    if ya:
        return ya.dir
    d = songs / juego / carpeta_de(titulo)
    return d if not d.exists() else d.with_name(f"{d.name}_{ident}")


# ---------------------------------------------------------------- cualquier pak de cancion (carpeta nueva o mod antiguo)
def es_paquete(pak: Path) -> bool:
    """El pak esta en songs/<juego>/<cancion>/data y no en <mod>/data/songs."""
    return pak.parent.name.lower() == "data"


def musica_de(pak: Path) -> Path:
    """Carpeta con el audio de ese pak."""
    return pak.parent if es_paquete(pak) else pak.parent.parent / "music"


def paks(mods: Path = MODS) -> list[Path]:
    """Todos los paks de cancion instalados: canciones en carpeta y mods con data/songs."""
    nuevos = [p for p in sorted((mods / "songs").glob(f"*/*/data/*{PAK}")) if not p.parents[1].name.startswith("_")]
    return nuevos + sorted(p for p in mods.glob(f"*/data/songs/*{PAK}") if p.parents[2].name != "_cache")


def pak_de(destino: Path) -> Path:
    """El unico pak de una cancion, dada su carpeta (paquete o mod)."""
    hay = sorted((destino / "data").glob(f"*{PAK}")) or sorted((destino / "data" / "songs").glob(f"*{PAK}"))
    if len(hay) != 1:
        raise SystemExit(f"{destino}: se esperaba un *{PAK}, hay {len(hay)}")
    return hay[0]


def motivo_editada(ident: str, pak: Path) -> str:
    """Por que se sabe que la cancion se ha editado a mano ('' si no consta): no hay que volver a convertirla encima."""
    if any(pak.parent.glob(f"{ident}*.edfx")):
        return "tiene efectos de DE Studio"
    if (ROOT / "DEStudio" / "proyectos" / f"{ident}.desp").is_file():
        return "tiene proyecto de DE Studio"
    if any((ROOT / "DEStudio" / "backups").glob(f"*__{ident}{PAK}.*")):
        return "se ha guardado desde DE Studio"
    return ""


# ---------------------------------------------------------------- estado de los conversores (que ya esta convertido)
def lee_estado(songs: Path = SONGS) -> dict[str, str]:
    p = songs / "_estado.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}


def escribe_estado(estado: dict[str, str], songs: Path = SONGS) -> None:
    songs.mkdir(parents=True, exist_ok=True)
    tmp = songs / "_estado.tmp"
    tmp.write_text(json.dumps(dict(sorted(estado.items())), indent=1), encoding="utf-8")
    os.replace(tmp, songs / "_estado.json")
