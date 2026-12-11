"""Titulo, artista, anio... de las canciones de un juego de la familia de World Tour, leidos de su propia lista.

World Tour, Metallica, Smash Hits y Van Halen la guardan igual: permanent_songlist_props en PAK/qb.pab y los textos en
PAK/qs.pak. Los tutoriales y las canciones de prueba del estudio no cuentan (no tienen tabla de puntuaciones).
"""
from __future__ import annotations

import re
from pathlib import Path

import anim_origen
from qb_io import QbFile, QbStruct
from song_package import genero
from wor_pak import dechnk, read_pak
from wt_chart import parse_qs, qbkey

PROPS = qbkey("permanent_songlist_props")


def _textos(comp: Path) -> dict[int, str]:
    out: dict[int, str] = {}
    for p in sorted((comp / "PAK").glob("*qs.pak.xen")) or sorted((comp / "PAK").glob("qs*.pak.xen")):
        for e in read_pak(dechnk(p.read_bytes()))[0]:
            if e.data[:2] == b"\xff\xfe":
                for k, v in parse_qs(e.data).items():
                    out.setdefault(k, v)
    return out


def _limpia(s: str) -> str:
    """Quita los codigos de formato del texto ("\\L" = literal, "\\c3" = color...)."""
    return re.sub(r"\\(L|c.|b|s.)", "", s).strip().strip('"').strip()


def _capital(s: str) -> str:
    """En el disco van EN MAYUSCULAS. Las siglas sin vocales (YYZ) se quedan."""
    if not s.isupper():
        return s
    return re.sub(r"[^\W\d_][\w']*", lambda m: m.group() if len(m.group()) > 1 and not re.search("[AEIOU]|Y$", m.group())
                  else m.group().capitalize(), s)


def _de_wor(s: QbStruct, nombres) -> dict[str, str]:
    g, c = (nombres.get(s.get(qbkey(k)), "").lower() for k in ("genre", "singer"))
    out = {"genre": genero(g), "singer": c if c in ("male", "female") else ""}
    return {k: v for k, v in out.items() if v}


def canciones(data: Path) -> dict[str, dict]:
    """{nombre en minusculas: title, artist, year, genre, singer}; en Smash Hits, tambien ghver (de que juego era)"""
    comp = anim_origen._comprimidos(Path(data))
    nombres, textos, out = anim_origen.Nombres.carga(), _textos(comp), {}
    for _t, _k, d in anim_origen.archivos_pak(comp / "PAK" / "qb.pak.xen"):
        if PROPS.to_bytes(4, "big") not in d:
            continue
        try:
            it = QbFile(d).find(PROPS)
        except Exception:       # otro script que solo la nombra
            continue
        if it is None or not isinstance(it.value, QbStruct):
            continue
        for m in it.value.members:
            s = m.value
            if not isinstance(s, QbStruct) or not s.get(qbkey("leaderboard")):
                continue
            nombre = s.get(qbkey("name"))
            titulo = _limpia(textos.get(s.get(qbkey("title")), ""))
            if not nombre or not titulo or titulo.upper().startswith("DEBUG"):
                continue
            anio = re.search(r"\d{4}", textos.get(s.get(qbkey("year")), ""))
            out[nombre.decode("latin-1").lower()] = {
                "title": _capital(titulo), "artist": _capital(_limpia(textos.get(s.get(qbkey("artist")), ""))),
                "year": int(anio.group()) if anio else 0,
                **_de_wor(s, nombres)}
            if s.get(qbkey("ghver")):
                out[nombre.decode("latin-1").lower()]["ghver"] = s.get(qbkey("ghver"))
        break
    return out


if __name__ == "__main__":
    import sys
    for n, c in sorted(canciones(Path(sys.argv[1])).items()):
        print(f"{n:24} {c}")
