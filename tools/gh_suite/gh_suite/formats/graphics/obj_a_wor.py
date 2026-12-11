#!/usr/bin/env python3
"""Pasa un modelo .obj (cualquier programa 3D lo exporta) a los .mdl + .tex que van en data/models/ de una cancion.

    python tools/obj_a_wor.py dragon.obj                     dragon.mdl + dragon.tex junto al .obj
    python tools/obj_a_wor.py dragon.obj -o CARPETA/data/models --escala 0.01

Y arriba y 1 unidad = 1 metro (--escala para otras). La textura es la del material (map_Kd del .mtl); sin textura, su
color (Kd). Cada material sale en su archivo: dragon_cuerpo.mdl, dragon_alas.mdl... y en data.q va un model por cada uno.
"""
from __future__ import annotations

import argparse
import io
import math
import re
import sys
from pathlib import Path

from gh_suite.formats.charts.wt_chart import qbkey
from gh_suite.formats.graphics import wor_model as W


def lee_mtl(p: Path) -> dict[str, dict]:
    mats: dict[str, dict] = {}
    m: dict = {}
    for ln in p.read_text(encoding="utf-8", errors="replace").splitlines() if p.is_file() else []:
        k, _, v = ln.strip().partition(" ")
        v = v.strip()
        if k == "newmtl":
            m = mats.setdefault(v, {})
        elif k == "Kd":
            m["color"] = tuple(float(x) for x in v.split()[:3])
        elif k == "map_Kd":                 # puede llevar opciones delante: la ruta es lo ultimo
            ruta = p.parent / v if (p.parent / v).is_file() else p.parent / v.split()[-1]
            m["imagen"] = ruta
    return mats


def _normal(a, b, c) -> tuple[float, float, float]:
    u, v = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    largo = math.sqrt(sum(x * x for x in n)) or 1.0
    return tuple(x / largo for x in n)


def lee_obj(p: Path, escala: float = 1.0) -> tuple[dict[str, W.Mesh], dict[str, dict]]:
    """({material: malla}, materiales)"""
    v, vt, vn = [], [], []
    mallas: dict[str, W.Mesh] = {}
    vistos: dict[str, dict] = {}
    mats: dict[str, dict] = {}
    mat = ""
    for num, ln in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        x = ln.split()
        if not x:
            continue
        if x[0] == "v":
            v.append(tuple(float(n) * escala for n in x[1:4]))
        elif x[0] == "vt":
            vt.append((float(x[1]), float(x[2]) if len(x) > 2 else 0.0))
        elif x[0] == "vn":
            vn.append(tuple(float(n) for n in x[1:4]))
        elif x[0] == "mtllib":
            mats.update(lee_mtl(p.parent / ln.split(None, 1)[1].strip()))
        elif x[0] == "usemtl":
            mat = ln.split(None, 1)[1].strip() if len(x) > 1 else ""
        elif x[0] == "f":
            m, ya = mallas.setdefault(mat, W.Mesh()), vistos.setdefault(mat, {})
            try:
                esquinas = []
                for e in x[1:]:
                    i = [int(n) if n else 0 for n in e.split("/")] + [0, 0]
                    esquinas.append(tuple(n - 1 if n > 0 else len(lst) + n if n < 0 else -1
                                          for n, lst in zip(i, (v, vt, vn))))
                plana = _normal(*(v[e[0]] for e in esquinas[:3]))
                idx = []
                for e in esquinas:
                    clave = (e, plana if e[2] < 0 else None)
                    if clave not in ya:
                        ya[clave] = len(m.pos)
                        m.pos.append(v[e[0]])
                        m.uv.append(vt[e[1]] if e[1] >= 0 else (0.0, 0.0))
                        m.normal.append(vn[e[2]] if e[2] >= 0 else plana)
                        m.color.append((1.0, 1.0, 1.0, 1.0))
                    idx.append(ya[clave])
            except (ValueError, IndexError) as ex:
                raise ValueError(f"{p.name}, linea {num}: cara mal escrita ({ex})") from None
            m.tris += [(idx[0], idx[k], idx[k + 1]) for k in range(1, len(idx) - 1)]
    return {k: m for k, m in mallas.items() if m.tris}, mats


def _png(p: Path) -> bytes:
    from PIL import Image
    b = io.BytesIO()
    with Image.open(p) as im:
        im.convert("RGBA").save(b, "PNG")
    return b.getvalue()


def convierte(obj: Path, salida: Path, escala: float = 1.0, textura: Path | None = None) -> list[Path]:
    mallas, mats = lee_obj(obj, escala)
    if not mallas:
        raise ValueError(f"{obj.name}: no tiene caras")
    salida.mkdir(parents=True, exist_ok=True)
    limpio = lambda s: re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_") or "modelo"   # noqa: E731
    out: list[Path] = []
    for mat, malla in mallas.items():
        info = mats.get(mat, {})
        imagen = textura or info.get("imagen")
        if imagen and not Path(imagen).is_file():
            print(f"  ! {mat or obj.stem}: no esta la textura {imagen}; va con su color")
            imagen = None
        png = _png(Path(imagen)) if imagen else W.white_png()
        difuso = (1.0, 1.0, 1.0, 1.0) if imagen else (*info.get("color", (1.0, 1.0, 1.0)), 1.0)
        trozos = W.split_mesh(malla)
        for i, t in enumerate(trozos):
            n = limpio(obj.stem) + (f"_{limpio(mat)}" if len(mallas) > 1 else "") + (f"_{i + 1}" if len(trozos) > 1 else "")
            clave = qbkey(f"{n}_tex")
            f = salida / f"{n}.mdl"
            f.write_bytes(W.build_mdl(t, n, clave, difuso))
            f.with_suffix(".tex").write_bytes(W.build_tex([(clave, png)]))
            out.append(f)
            print(f"  {f.name} + {f.stem}.tex: {len(t.pos)} vertices, {len(t.tris)} triangulos")
    return out


def _solid_png(rgba: tuple[int, int, int, int], size: int = 4) -> bytes:
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGBA", (size, size), rgba).save(b, "PNG")
    return b.getvalue()


def convierte_personaje_skin(obj: Path, skin_out: Path, escala: float = 1.0) -> tuple[Path, Path]:
    """Convierte un .obj multi-material en un unico <nombre>.skin.xen + <nombre>.tex.xen para personaje WoR."""
    from functools import reduce
    from gh_suite.formats.graphics import gh_scene

    mallas, mats = lee_obj(obj, escala)
    if not mallas:
        raise ValueError(f"{obj.name}: no tiene caras")

    limpio = lambda s: re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_") or "modelo"  # noqa: E731
    scenes: list[bytes] = []
    normal_key = qbkey("re_flat_normal_tex")
    spec_key = qbkey("re_gray_spec_tex")
    tex_entries: list[tuple[int, bytes]] = [
        (normal_key, _solid_png((128, 128, 255, 255))),
        (spec_key, _solid_png((128, 128, 128, 255))),
    ]
    seen_keys: set[int] = {normal_key, spec_key}

    for mat, malla in mallas.items():
        info = mats.get(mat, {})
        imagen = info.get("imagen")
        if imagen and not Path(imagen).is_file():
            imagen = None
        png = _png(Path(imagen)) if imagen else W.white_png()
        for i, trozo in enumerate(W.split_mesh(malla)):
            nombre = f"{limpio(obj.stem)}_{limpio(mat)}_{i}"
            clave = qbkey(f"{nombre}_tex")
            scenes.append(W.build_rigged_skin(trozo, nombre, clave, normal_key, spec_key))
            if clave not in seen_keys:
                seen_keys.add(clave)
                tex_entries.append((clave, png))

    merged_skin = reduce(gh_scene.merge_scenes, scenes)
    skin_out.parent.mkdir(parents=True, exist_ok=True)
    if not skin_out.name.lower().endswith(".skin.xen"):
        skin_out = skin_out.with_name(f"{skin_out.stem}.skin.xen")
    tex_out = skin_out.with_name(skin_out.name[: -len(".skin.xen")] + ".tex.xen")
    skin_out.write_bytes(merged_skin)
    tex_out.write_bytes(W.build_tex(tex_entries))
    return skin_out, tex_out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("obj", type=Path)
    ap.add_argument("-o", "--salida", type=Path, help="carpeta de salida (por defecto, la del .obj)")
    ap.add_argument("--escala", type=float, default=1.0)
    ap.add_argument("--textura", type=Path, help="imagen para todo el modelo, en vez de la del .mtl")
    a = ap.parse_args()
    try:
        out = convierte(a.obj, a.salida or a.obj.parent, a.escala, a.textura)
    except (ValueError, OSError) as e:
        print(f"ERROR {e}")
        return 1
    print("en data.q:")
    for f in out:
        print(f"  model file = '{f.stem}' t = 10 dur = 20 pos = (0, 0, 2)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
