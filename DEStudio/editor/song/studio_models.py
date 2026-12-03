"""Objetos 3D de DE Studio en modo "modelo real" -> modelos de WoR dentro del pak de la cancion.

El editor (web/src/camera/realmodels.js) manda, por objeto, sus mallas por material (arrays en base64, espacio propio
del objeto con su escala aplicada; el mundo del editor ya es el de WoR), su tramo de tiempo, su pose inicial y su
movimiento muestreado. Aqui cada parte se convierte con tools/wtde2wor/wor_model.py (.mdl sin luz con textura y color
de vertice) y song_extras.apply_pak la mete en el pak con el origen "s" (nombres s_<cancion>_<n> y
<cancion>.studio.edfx): no toca los extras de Blender ni los modelos del juego.
"""
from __future__ import annotations

import base64
import shutil
import sys
from array import array
from pathlib import Path

from ..core import paths

sys.path.insert(0, str(paths.ROOT / "tools" / "wtde2wor"))

PAK_WARN = 24 * 1024 * 1024


def _arr(b64: str, code: str, width: int) -> list[tuple]:
    a = array(code)
    a.frombytes(base64.b64decode(b64))
    if sys.byteorder != "little":
        a.byteswap()
    if len(a) % width:
        raise ValueError("array de malla con tamano incorrecto")
    return [tuple(a[i:i + width]) for i in range(0, len(a), width)]


def mesh_of(part: dict):
    import wor_model as W
    pos, nor = _arr(part["pos"], "f", 3), _arr(part["normal"], "f", 3)
    col, uv, tris = _arr(part["color"], "f", 4), _arr(part["uv"], "f", 2), _arr(part["tris"], "I", 3)
    if not (len(pos) == len(nor) == len(col) == len(uv)):
        raise ValueError("arrays de malla de tamano distinto")
    n = len(pos)
    if any(i >= n for t in tris for i in t):
        raise ValueError("triangulo con un vertice que no existe")
    return W.Mesh(pos, nor, col, uv, [tuple(int(i) for i in t) for t in tris])


def apply(pak: Path, song: str, models: list | None) -> dict:
    """Escribe (o quita, sin modelos) los modelos reales del editor en el pak y en <cancion>.studio.edfx."""
    import song_extras as X
    import wor_model as W
    from wt_chart import qbkey

    edfx = X.edfx_path(pak, song, "s")
    out = paths.CACHE / "studio_models" / song
    if not models:
        if edfx.exists():
            X.apply_pak(pak, song, None, None, "s")
        return {"models": 0, "objects": 0, "warnings": []}
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    objects, warns, k = [], [], 0
    for m in models:
        name = m.get("name") or f"objeto {m.get('id')}"
        for part in m.get("parts", []):
            img = base64.b64decode(part["image"]) if part.get("image") else W.white_png()
            chunks = W.split_mesh(mesh_of(part))
            for ch in chunks:
                if k >= X.MAX_MODELS:
                    warns.append(f"{name}: se llego al maximo de {X.MAX_MODELS} modelos por cancion; el resto no se exporta")
                    break
                mname = f"s_{song}_{k}"
                tex_key = qbkey(f"{mname}_tex")
                mdl, tex = out / f"{mname}.mdl", out / f"{mname}.tex"
                mdl.write_bytes(W.build_mdl(ch, mname, tex_key, tuple(part.get("diffuse") or (1, 1, 1, 1))))
                tex.write_bytes(W.build_tex([(tex_key, img)]))
                objects.append({"files": [str(mdl), str(tex)], "t": m["t"] / 1000, "dur": m["dur"] / 1000,
                                "pos": m["pos"], "quat": m["quat"], "keys": m.get("keys") or []})
                k += 1
    r = X.apply_pak(pak, song, {"objects": objects}, None, "s")
    size = pak.stat().st_size
    if size > PAK_WARN:
        warns.append(f"el pak de la cancion ocupa {size / 1048576:.1f} MB: puede no caber en memoria (simplifica los modelos)")
    return {"models": r["models"], "objects": len(models), "pak_mb": round(size / 1048576, 2), "warnings": warns}
