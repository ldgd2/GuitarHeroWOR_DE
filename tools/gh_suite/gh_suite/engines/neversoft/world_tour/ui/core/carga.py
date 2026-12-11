"""Pantalla de carga: el video del juego (loading_flipbook, el cuaderno con pegatinas) y sus consejos en cada idioma.

El video se usa tal cual; si viene en orden de bytes de PC ("BIKi") se le da la vuelta a cada palabra de 32 bits, que es
como los lee WoR ("iKIB"). Los consejos no estan en los textos de WoR: van escritos en el script de la pantalla
(wt_loading.q), uno por idioma nativo.
"""
from __future__ import annotations

import re
import tempfile
from pathlib import Path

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


def video_pc(d: bytes) -> bytes:
    """Lo contrario: en el orden que entiende OpenCV."""
    if d[:4] != b"iKIB":
        return d
    d += bytes(-len(d) % 4)
    out = bytearray(len(d))
    for i in range(4):
        out[i::4] = d[3 - i::4]
    return bytes(out)


def dura(d: bytes) -> float:
    """Segundos de un video "iKIB" (fotogramas y fotogramas por segundo de su cabecera)."""
    fotogramas, num, den = (int.from_bytes(d[o:o + 4], "big") for o in (8, 28, 32))
    return fotogramas * den / num


def animacion(d: bytes) -> tuple[bytes, str] | None:
    """Lo que se mueve de un video que se repite, para re-wor/src/de/loading_anim.cpp: (PNG en rejilla, medidas).
    Hace falta OpenCV para leer el video; sin el, la pantalla funciona igual pero se para mientras carga."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        print("  aviso: sin OpenCV (pip install opencv-python) la pantalla de carga se queda quieta mientras carga")
        return None
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "carga.bik"
        f.write_bytes(video_pc(d))
        c = cv2.VideoCapture(str(f))
        fps, fotos = c.get(cv2.CAP_PROP_FPS), []
        while (r := c.read())[0]:
            fotos.append(r[1])
        c.release()
    if len(fotos) < 2 or len(fotos) > 60 or fps <= 0:
        print("  aviso: el video de carga no se pudo leer o no es un bucle corto: se queda quieto mientras carga")
        return None
    a = np.stack([cv2.resize(x, (1280, 720), interpolation=cv2.INTER_AREA) for x in fotos])
    # a un cuarto de tamano: asi el ruido de compresion del video no cuenta como movimiento
    q = np.stack([cv2.resize(x, (320, 180), interpolation=cv2.INTER_AREA) for x in a]).astype(int)
    mueve = cv2.resize(((q.max(0) - q.min(0)).max(2) > 24).astype(np.uint8), (1280, 720), interpolation=cv2.INTER_NEAREST)
    mascara = cv2.GaussianBlur(cv2.dilate(mueve, np.ones((15, 15), np.uint8)) * 255, (9, 9), 0)
    ys, xs = np.where(mascara)
    if not len(ys):
        return None
    x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
    w, h, cols = x1 - x0, y1 - y0, max(1, 4096 // (x1 - x0))
    cols = min(cols, 5, len(a))
    filas = -(-len(a) // cols)
    hoja = np.zeros((filas * h, cols * w, 4), np.uint8)
    m = mascara[y0:y1, x0:x1]
    for i, x in enumerate(a):
        celda = hoja[i // cols * h:(i // cols + 1) * h, i % cols * w:(i % cols + 1) * w]
        celda[..., :3] = np.where(m[..., None] > 0, x[y0:y1, x0:x1], 0)
        celda[..., 3] = m
    return cv2.imencode(".png", hoja)[1].tobytes(), f"{x0} {y0} {w} {h} {cols} {len(a)} {fps:g}\n"


def en_idiomas(j: Juego, clave: str) -> list[str]:
    """Un texto del juego en los cinco idiomas nativos (orden de re_lang_boot)."""
    out = [textos(j, pak).get(int(clave, 16)) for pak in IDIOMAS]
    if None in out:
        raise Falta(f"texto {clave}")
    return [_limpia(x) for x in out]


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
        t = textos(origen, pak) or textos(origen, IDIOMAS[0])     # Metallica no trae espanol: va en ingles
        if any(k not in t for k in claves):
            raise Falta(f"textos de carga en {pak}")
        q += [f"        case {i}", "            tips = ["] + ([f'                w"{_limpia(t[k])}"' for k in claves] or ['                w" "']) + ["            ]"]
    q += ["    endswitch", "    return tips = <tips>", "endscript", ""]
    # nombre propio: dos temas pueden traer cada uno su video. Con "videos" en la ficha, uno al azar en cada carga
    # (Band Hero: el cartel de cada local)
    pelicula = f"{j.prefijo}_loading"
    v = video_xbox(video.read_bytes())
    out = {f"data/movies/{pelicula}.bik.xen": v}
    nombres, largo = [pelicula], dura(v)
    for i, rel in enumerate(c.get("videos", [])):
        extra = origen.root.parent / rel
        if not extra.is_file():
            raise Falta(f"video {rel}")
        x = video_xbox(extra.read_bytes())
        nombres.append(f"{pelicula}_{i + 1}")
        out[f"data/movies/{nombres[-1]}.bik.xen"] = x
        largo = max(largo, dura(x))
    if len(nombres) == 1:
        q += ["script re_wt_loading_pelicula", f'    return pelicula = "{pelicula}"', "endscript", ""]
    else:
        q += ["script re_wt_loading_pelicula", "    lista = [" + " ".join(f'"{n}"' for n in nombres) + " ]",
              f"    GetRandomValue name = i a = 0 b = {len(nombres) - 1} integer", "    return pelicula = (<lista> [ <i> ])",
              "endscript", ""]
    j.f["carga"] = dict(c, guion="\n".join(q), pelicula=pelicula, dura_s=round(max(largo, c["minimo_s"]), 2))
    if c["al_poner"] and (anim := animacion(video.read_bytes())):
        out[f"carga/{j.prefijo}.png"], out[f"carga/{j.prefijo}.txt"] = anim[0], anim[1].encode()
    return out
