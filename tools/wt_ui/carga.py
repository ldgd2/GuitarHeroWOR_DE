"""Pantalla de carga: el video del juego (loading_flipbook, el cuaderno con pegatinas) y sus consejos en cada idioma.

El video se usa tal cual; si viene en orden de bytes de PC ("BIKi") se le da la vuelta a cada palabra de 32 bits, que es
como los lee WoR ("iKIB"). Los consejos no estan en los textos de WoR: van escritos en el script de la pantalla
(wt_loading.q), uno por idioma nativo.
"""
from __future__ import annotations

import re

from juego import Falta, Juego

IDIOMAS = ["qs", "qs_s", "qs_f", "qs_g", "qs_i"]     # mismo orden que re_lang_boot (qb/options_graphics.q)


def textos(j: Juego, pak: str) -> dict[int, str]:
    out: dict[int, str] = {}
    for e in j.pak(f"PAK/{pak}.pak.xen"):
        if e.data[:2] == b"\xff\xfe":
            for k, v in re.findall(r'^\s*([0-9a-fA-F]{8})\s+"(.*)"\s*$', e.data[2:].decode("utf-16-le", "ignore"), re.M):
                out[int(k, 16)] = v
    return out


def video_xbox(d: bytes) -> bytes:
    if d[:4] == b"iKIB":
        return d
    if d[:4] != b"BIKi":
        raise Falta("video de carga: no es Bink 1")
    d += bytes(-len(d) % 4)
    out = bytearray(len(d))
    for i in range(4):
        out[i::4] = d[3 - i::4]
    return bytes(out)


def dura(d: bytes) -> float:
    """Segundos de un video "iKIB" (fotogramas y fotogramas por segundo de su cabecera)."""
    fotogramas, num, den = (int.from_bytes(d[o:o + 4], "big") for o in (8, 28, 32))
    return fotogramas * den / num


def _limpia(s: str) -> str:
    s = s.replace("\\L", "").replace("\\_", " ").replace("Èchale", "Échale")
    for a, b in (("’", "'"), ("‘", "'"), ("“", "'"), ("”", "'"), ("œ", "oe"), ("…", "..."), ("–", "-"), ('"', "'"), ("\\", "")):
        s = s.replace(a, b)
    return s.encode("latin1", "replace").decode("latin1").strip()


def construye(j: Juego) -> dict[str, bytes]:
    """Archivos del tema. Deja en la ficha lo que rellena wt_loading.q."""
    origen, c = j, j.f["carga"]
    while not (video := origen.root.parent / c["video"]).is_file():
        if origen.base is None:
            raise Falta(f"video {c['video']}")
        j.prestado["pantalla de carga"] = origen.base.nombre
        origen = origen.base
        c = origen.f["carga"]
    claves = [int(x, 16) for x in c["consejos"]]
    q = ["script re_wt_loading_tips", "    switch ($re_lang_boot)"]
    for i, pak in enumerate(IDIOMAS):
        t = textos(origen, pak)
        if any(k not in t for k in claves):
            raise Falta(f"textos de carga en {pak}")
        q += [f"        case {i}", "            tips = ["] + [f'                w"{_limpia(t[k])}"' for k in claves] + ["            ]"]
    q += ["    endswitch", "    return tips = <tips>", "endscript", ""]
    # nombre propio: dos temas pueden traer cada uno su video
    pelicula = f"{j.prefijo}_loading"
    v = video_xbox(video.read_bytes())
    j.f["carga"] = dict(c, guion="\n".join(q), pelicula=pelicula, dura_s=round(dura(v), 2))
    return {f"data/movies/{pelicula}.bik.xen": v}
