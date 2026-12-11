"""Perfiles de post-proceso de otro juego de la saga (scripts/engine/tod_profiles.qb) a re-wor/mods/postfx/<juego>.toml.

Cada perfil <nombre>_tod_manager tiene una lista screen_FX de efectos de pantalla del motor. Se exportan los que dan
color o textura a la imagen (los DOF_* y similares, solo desenfoque por camara, no):
  bright_sat  brightness, contrast, saturation, hue y el mezclador de canales (red_mix_r ... blue_mix_b)
  bloom2      colormodulate (rgb * a), saturation, Thickness
  vignette    inner_radius, outer_radius (centro = 0, borde ~1), color, alpha
  noise2      intensity, uv (repeticion de la textura de grano)
  noise       el grano antiguo de Metallica: intensity, Scale, jitterrate
  inkblotch   rayas y manchas de pelicula de Metallica: scratchcolor, blotchcolor (rgba), intervala/intervalb
              (segundos entre cambios), xtiling/ytiling, rotationa/rotationb (grados)
Warriors of Rock no tiene inkblotch ni noise; los demas los tiene, pero estos perfiles no. re-wor los pinta en su
pasada propia (render_sandbox.cpp) cuando una cancion (.edfx o los scripts TOD_Proxim_Apply_*) o un estilo visual
(mods/shaders, `look`) los pide.

qb_io devuelve los float (sueltos y en arrays) como sus bits: se convierten aqui.
"""
from __future__ import annotations

import re
import struct
from pathlib import Path

from gh_suite.containers.neversoft.cas_archive import qbkey
from gh_suite.formats.animation.anim_origen import archivos_pak
from gh_suite.formats.graphics.material_library import pack_name
from gh_suite.formats.qb.qb_io import QbArray, QbFile, QbStruct

TOD_PROFILES = qbkey("scripts\\engine\\tod_profiles.qb")
KEEP = ("bright_sat", "bloom2", "vignette", "noise2", "noise", "inkblotch")
COLOR_TYPES = ("bright_sat", "vignette", "noise", "inkblotch")   # un perfil sin ninguno de estos no es un "look"
PARAMS = ["on", "type", "screen_FX", "brightness", "contrast", "hue", "saturation", "colormodulate", "Thickness",
          "inner_radius", "outer_radius", "color", "alpha", "intensity", "uv", "Scale", "jitterrate", "scratchcolor",
          "blotchcolor", "intervala", "intervalb", "xtiling", "ytiling", "rotationa", "rotationb"]
PARAMS += [f"{c}_mix_{x}" for c in ("red", "green", "blue") for x in "rgb"]
KEY = {qbkey(p): p for p in PARAMS}
# Abreviatura del juego para los nombres de los looks (sh_metal_bw_grainy...)
SHORT = {"Smash_Hits": "sh", "World_Tour": "wt", "Metallica": "ghm", "Van_Halen": "ghvh", "Band_Hero": "bh",
         "Guitar_Hero_5": "gh5"}


def _f(bits) -> float:
    return round(struct.unpack(">f", struct.pack(">I", int(bits) & 0xFFFFFFFF))[0], 4)


def _value(kind: str, v):
    if kind == "float":
        return _f(v)
    if kind == "int":
        return int(v)
    if isinstance(v, QbArray) and v.elem == "float":
        return [_f(x) for x in v.values]
    if isinstance(v, QbArray) and v.elem == "int":
        return [float(x) for x in v.values]
    return v


def _short(folder: str) -> str:
    for k, s in SHORT.items():
        if k.lower() in folder.lower():
            return s
    return re.sub(r"[^a-z0-9]+", "", folder.lower())[:6]


def read_profiles(game_root: str | Path, names: dict[int, str]) -> dict[str, list[dict]]:
    """{nombre del perfil: [efecto]} de los perfiles con color/textura. names: clave -> nombre (diccionario del SDK)."""
    from gh_suite.formats.graphics.visual_style import _qb_pak
    tod = next((d for _t, k, d in archivos_pak(_qb_pak(Path(game_root))) if k == TOD_PROFILES), None)
    if tod is None:
        raise FileNotFoundError("no encontre scripts/engine/tod_profiles.qb en qb.pak")
    out = {}
    type_key = qbkey("type")
    sfx_key = qbkey("screen_FX")
    types = {qbkey(t): t for t in KEEP}
    for it in QbFile(tod).items:
        if not isinstance(it.value, QbStruct):
            continue
        prof = names.get(it.name)
        if not prof:
            continue
        sfx = it.value.get(sfx_key)
        if not isinstance(sfx, QbArray):
            continue
        effects = []
        for e in sfx.values:
            if not isinstance(e, QbStruct):
                continue
            t = types.get(e.get(type_key))
            if t is None:
                continue
            fx = {"tipo": t}
            for m in e.members:
                n = KEY.get(m.name)
                if n and n not in ("type", "screen_FX"):
                    fx[n] = _value(m.kind, m.value)
            if fx.get("on", 1):
                fx.pop("on", None)
                effects.append(fx)
        if prof.lower() == "default_tod_manager" or any(fx["tipo"] in COLOR_TYPES for fx in effects):
            out[prof] = effects
    return out


def _toml_val(v) -> str:
    if isinstance(v, list):
        return "[" + ", ".join(_toml_val(x) for x in v) + "]"
    if isinstance(v, float):
        return repr(v)
    if isinstance(v, int):
        return str(v)
    return '"' + str(v) + '"'


def look_name(short: str, profile: str) -> str:
    base = re.sub(r"_tod_manager$", "", profile, flags=re.I).lower()
    return f"{short}_{'default' if base == 'default_tod_manager' else base}"


def build_looks(game_root: str | Path, out_dir: str | Path, keys_file: str | Path) -> dict:
    game_root, out_dir = Path(game_root), Path(out_dir)
    names = {}
    for line in Path(keys_file).read_text(encoding="utf-8", errors="replace").splitlines():
        p = line.split(" ", 1)
        if len(p) == 2:
            try:
                names[int(p[0], 16)] = p[1].strip()
            except ValueError:
                pass
    folder, shown = pack_name(game_root)
    short = _short(folder)
    profiles = read_profiles(game_root, names)
    lines = [f"# Perfiles de post-proceso de {shown} (scripts/engine/tod_profiles.qb), exportados por gh_suite.",
             "# Cada tabla es un look: una cancion lo usa con `fx <look> ...` en su .edfx (o con los scripts",
             "# TOD_Proxim_Apply_* de Metallica/Smash Hits) y un estilo visual con `look = \"<look>\"`.",
             f'juego = "{shown}"', ""]
    looks = []
    for prof, effects in profiles.items():
        ln = look_name(short, prof)
        looks.append(ln)
        lines += [f"[{ln}]", f'perfil = "{prof}"']
        for fx in effects:
            t = fx.pop("tipo")
            body = ", ".join(f"{k} = {_toml_val(v)}" for k, v in fx.items())
            lines.append(f"{t} = {{ {body} }}")
        lines.append("")
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / f"{folder}.toml"
    dest.write_text("\n".join(lines), encoding="utf-8")
    return {"archivo": str(dest), "juego": shown, "looks": looks}


KEYS_FILES = {"sh": "ghsmash_keys.txt", "wt": "ghwt_360_keys.txt", "ghm": "ghm_keys.txt", "bh": "bh_keys.txt",
              "gh5": "gh5_keys.txt"}


def keys_file_for(game_root: str | Path, checksums_dir: str | Path) -> Path | None:
    """Diccionario de claves del SDK para un juego (para los nombres de sus perfiles), o None si no hay."""
    f = KEYS_FILES.get(_short(pack_name(Path(game_root))[0]))
    p = Path(checksums_dir) / f if f else None
    return p if p and p.exists() else None
