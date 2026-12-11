"""Estilos visuales para re-wor: el post-proceso de otro juego de la saga (mods/shaders/<Juego>/shaders.toml).

Lo que hace que GH5 o Band Hero "se vean como ellos" no estan en los materiales sino en el perfil de efectos de pantalla
del motor, Default_TOD_Manager.screen_FX (scripts/engine/tod_profiles.qb), que los tres juegos comparten casi entero:
    - motion blur, DOF, bloom2, godray, ruido: iguales;
    - Ambient_Occlusion: solo WoR (oscurece la escena);
    - Tone_Map (LUT 3D de color): WoR usa la suya lut_default_dnc (satura x1.13, contraste x1.08), Band Hero la
      identidad y GH5 lut_desat_w_gain_dnc.
Las LUT van en pak/luts/global_color_luts.tex (dentro de zones/z_in_game.pak): texturas 3D 32x32x32 8888 con el
"tiled" de volumen de Xenos (XGRAPHICS::TileVolume; texeles ARGB, x = rojo, y = verde, z = azul).

El estilo se escribe como shaders.toml (+ lut.png, tira de 1024x32: x = r + 32*b, y = g) y re-wor lo aplica en vivo
(src/de/shader_packs.cpp, native_fx.cpp, render_sandbox.cpp) sin tocar archivos del juego.
"""
from __future__ import annotations

import re
import struct
from pathlib import Path

import numpy as np
from PIL import Image

from gh_suite.containers.neversoft.cas_archive import qbkey
from gh_suite.formats.animation.anim_origen import archivos_pak
from gh_suite.formats.graphics import gh_tex
from gh_suite.formats.graphics.material_library import pack_name

TOD_PROFILES = (qbkey("scripts\\engine\\tod_profiles.qb"),)
GLOBAL_LUTS = qbkey("pak\\luts\\global_color_luts.tex")
AO_NAME = struct.pack(">I", qbkey("Ambient_Occlusion"))
N = 32


def tiled3d(x, y, z, pitch: int, height: int, bpb_log2: int):
    """Direccion de un texel en una textura 3D "tiled" de Xenos (rexsdk texture/util.cpp GetTiledOffset3D)."""
    pitch = (pitch + 31) & ~31
    height = (height + 31) & ~31
    macro_outer = ((y >> 4) + (z >> 2) * (height >> 4)) * (pitch >> 5)
    macro = ((((x >> 5) + macro_outer) << (bpb_log2 + 6)) & 0xFFFFFFF) << 1
    micro = (((x & 7) + ((y & 6) << 2)) << (bpb_log2 + 6)) >> 6
    offset_outer = ((y >> 3) + (z >> 2)) & 1
    offset1 = offset_outer + ((((x >> 3) + (offset_outer << 1)) & 3) << 1)
    offset2 = ((macro + (micro & ~15)) << 1) + (micro & 15) + ((z & 3) << (bpb_log2 + 6)) + ((y & 1) << 4)
    a = (offset1 & 1) << 3
    a += (offset2 >> 6) & 7
    a <<= 3
    a += offset1 & ~1
    a <<= 2
    a += offset2 & ~511
    a <<= 3
    a += offset2 & 63
    return a


def decode_lut(data: bytes) -> np.ndarray:
    """LUT 32^3 de un .tex de X360 -> array [b][g][r][rgb] uint8."""
    z, y, x = np.meshgrid(np.arange(N), np.arange(N), np.arange(N), indexing="ij")
    off = tiled3d(x, y, z, N, N, 2)
    raw = np.frombuffer(data, dtype=np.uint8)
    px = raw[(off[..., None] + np.arange(4)).reshape(-1)].reshape(N, N, N, 4)
    return px[..., 1:4].copy()   # ARGB -> RGB


def identity_lut() -> np.ndarray:
    g = np.round(np.arange(N) * 255 / (N - 1)).astype(np.uint8)
    b, gg, r = np.meshgrid(g, g, g, indexing="ij")
    return np.stack([r, gg, b], -1)


def lut_strip(lut: np.ndarray) -> Image.Image:
    """[b][g][r][rgb] -> tira de (N*N) x N: x = r + N*b, y = g."""
    return Image.fromarray(lut.transpose(1, 0, 2, 3).reshape(N, N * N, 3), "RGB")


def _qb_pak(game_root: Path) -> Path:
    for rel in ("data/compressed/PAK/qb.pak.xen", "data/pak/qb.pak.xen", "compressed/PAK/qb.pak.xen", "pak/qb.pak.xen"):
        p = game_root / rel
        if p.exists():
            return p
    raise FileNotFoundError(f"no hay qb.pak.xen en {game_root}")


def _global_luts(game_root: Path) -> dict[int, np.ndarray]:
    for p in sorted(game_root.rglob("*.pak.xen"), key=lambda p: (p.name.lower() != "z_in_game.pak.xen", len(str(p)))):
        if "mods" in (part.lower() for part in p.parts):
            continue
        if p.name.lower() != "z_in_game.pak.xen":
            break
        for _t, k, d in archivos_pak(p):
            if k == GLOBAL_LUTS:
                out = {}
                for e in gh_tex.x360_entries(d):
                    w, h, dep = struct.unpack_from(">HHH", e["entry"], 8)
                    if (w, h, dep) == (N, N, N) and len(e["data"]) >= N * N * N * 4:
                        out[e["key"]] = decode_lut(e["data"])
                return out
    return {}


# Band Hero cambia de LUT segun el momento (su lightshow, LightShow_ApplyToneMap; la eleccion por snapshot es nativa).
# WoR no lo hace: se reparte por los moods de su lightshow. Reparto propio segun lo que hace cada LUT (medido):
#   sat x1.33 y contraste (tension), super saturada x1.58 (climax), calida brillante (prelude, exposition),
#   fria y luminosa (intro), sepia calida (resolution, fallingaction), la de estrella de Band Hero (starpower).
MOOD_LUTS = {
    "intro": "lut_cool_glow_dnc",
    "prelude": "lut_warm_glow_dnc",
    "exposition": "lut_warm_glow_dnc",
    "tension": "lut_sat_dnc",
    "climax": "lut_super_saturated_dnc",
    "resolution": "lut_warm_sepia_dnc",
    "fallingaction": "lut_warm_sepia_dnc",
    "starpower": "lut_starpower_dnc",
}


def _zone_luts(game_root: Path, names: set[str]) -> dict[str, np.ndarray]:
    """LUTs con nombre que estan en los paks de los escenarios (z_<escenario>_luts.tex)."""
    want = {qbkey(f"tex\\luts\\{n}.dds"): n for n in names}
    found: dict[str, np.ndarray] = {}
    for p in sorted(game_root.rglob("*.pak.xen")):
        if "zones" not in str(p).lower() or "mods" in (part.lower() for part in p.parts):
            continue
        try:
            files = archivos_pak(p)
        except Exception:  # noqa: BLE001
            continue
        for _t, _k, d in files:
            if d[:4] != b"\xfa\xce\xca\xa7":
                continue
            for e in gh_tex.x360_entries(d):
                n = want.get(e["key"])
                if n and n not in found:
                    w, h, dep = struct.unpack_from(">HHH", e["entry"], 8)
                    if (w, h, dep) == (N, N, N) and len(e["data"]) >= N * N * N * 4:
                        found[n] = decode_lut(e["data"])
        if len(found) == len(want):
            break
    return found


# Luces encendidas de los snapshots de todos los escenarios de WoR (.snp): saturacion media (HSV) 0.587, intensidad
# media 1.373. Band Hero (z_*_snp.qb) da 0.611 y 0.959, GH5 0.511 y 1.662: el color es parecido, cambia la intensidad.
WOR_LIGHT_SATURATION = 0.587
WOR_LIGHT_INTENSITY = 1.373
QB_FILE = 0xA7F505C4


def _light_stats(game_root: Path, max_zones: int = 40) -> tuple[float, float] | None:
    """(saturacion, intensidad) medias de las luces encendidas de los snapshots de un juego con z_*_snp.qb."""
    import colorsys
    from gh_suite.formats.qb.qb_io import QbArray, QbFile, QbStruct
    K = {x: qbkey(x) for x in ("r", "g", "b", "intensity")}
    sats, ints, zones = [], [], 0
    for p in sorted(game_root.rglob("*.pak.xen")):
        if zones >= max_zones:
            break
        if "zones" not in str(p).lower() or "mods" in (part.lower() for part in p.parts):
            continue
        try:
            files = archivos_pak(p)
        except Exception:  # noqa: BLE001
            continue
        for t, _k, d in files:
            if t != QB_FILE or len(d) < 100000:
                continue
            try:
                qb = QbFile(d)
            except Exception:  # noqa: BLE001
                continue
            snaps = next((it.value for it in qb.items if isinstance(it.value, QbStruct) and len(it.value.members) > 10),
                         None)
            if snaps is None:
                continue
            before = len(sats)
            for m in snaps.members:
                if not isinstance(m.value, QbArray):
                    continue
                for light in m.value.values:
                    if not isinstance(light, QbStruct):
                        continue
                    vals = [light.get(K[x]) for x in ("r", "g", "b", "intensity")]
                    if None in vals:
                        continue
                    # qb_io devuelve los float como sus bits
                    r, g, b, i = (struct.unpack(">f", struct.pack(">I", v & 0xFFFFFFFF))[0] for v in vals)
                    if i <= 0:
                        continue
                    ints.append(i)
                    sats.append(colorsys.rgb_to_hsv(*[min(1.0, max(0.0, c / 255)) for c in (r, g, b)])[1])
            zones += len(sats) > before
    return (sum(sats) / len(sats), sum(ints) / len(ints)) if sats else None


def read_style(game_root: str | Path) -> dict:
    """Post-proceso de un juego: {'ao': bool, 'tonemap': nombre de la LUT, 'lut': array o None si es la identidad}."""
    game_root = Path(game_root)
    tod = None
    for _t, k, d in archivos_pak(_qb_pak(game_root)):
        if k in TOD_PROFILES:
            tod = d
            break
    if tod is None:
        raise FileNotFoundError("no encontre scripts/engine/tod_profiles.qb en qb.pak")
    texs = re.findall(rb"tex\\LUTs\\[A-Za-z0-9_]+\.dds", tod)
    tonemap = texs[0].decode() if texs else ""
    lut = None
    if tonemap:
        luts = _global_luts(game_root)
        lut = luts.get(qbkey(tonemap.lower()))
        if lut is None:
            raise FileNotFoundError(f"la LUT {tonemap} no esta en global_color_luts ({len(luts)} LUTs)")
        if np.abs(lut.astype(int) - identity_lut().astype(int)).max() <= 2:
            lut = None
    moods = {}
    zone = _zone_luts(game_root, set(MOOD_LUTS.values()))
    if len(zone) >= 3:   # el juego tiene LUTs por momento (Band Hero); GH5 no
        moods = {m: zone[n] for m, n in MOOD_LUTS.items() if n in zone}
    ls = _light_stats(game_root)
    lights = (round(ls[0] / WOR_LIGHT_SATURATION, 2), round(ls[1] / WOR_LIGHT_INTENSITY, 2)) if ls else None
    return {"ao": AO_NAME in tod, "tonemap": tonemap, "lut": lut, "moods": moods, "lights": lights,
            "mood_names": {m: MOOD_LUTS[m] for m in moods}}


def build_style(game_root: str | Path, out_root: str | Path) -> dict:
    game_root, out_root = Path(game_root), Path(out_root)
    folder, shown = pack_name(game_root)
    st = read_style(game_root)
    dest = out_root / folder
    dest.mkdir(parents=True, exist_ok=True)
    for old in ("fxfiles", "data"):   # paquetes antiguos (librerias de materiales): ya no se usan
        if (dest / old).is_dir():
            import shutil
            shutil.rmtree(dest / old)
    lines = [f'nombre = "{shown}"', "", "[postproceso]",
             f"oclusion_ambiental = {'true' if st['ao'] else 'false'}",
             "tonemap_wor = false"]
    if st["lut"] is not None:
        lut_strip(st["lut"]).save(dest / "lut.png")
        lines.append('lut = "lut.png"')
    elif (dest / "lut.png").exists():
        (dest / "lut.png").unlink()
    lines.append(f"# tonemap original: {st['tonemap'] or 'ninguno'}")
    # look base del juego (su Default_TOD_Manager), si se exporto a mods/postfx con screen_looks.py
    from gh_suite.formats.graphics.screen_looks import _short
    looks_file = out_root.parent / "postfx" / f"{folder}.toml"
    base_look = f"{_short(folder)}_default"
    if looks_file.exists() and f"[{base_look}]" in looks_file.read_text(encoding="utf-8"):
        lines.append(f'look = "{base_look}"   # mods/postfx/{folder}.toml: su bright_sat, bloom y grano')
    if st["lights"]:
        lines += ["", "# luces de los escenarios de WoR, proporcion medida frente a las de este juego (1 = como WoR)",
                  "# saturacion: 0 = blancas; intensidad: multiplica la de cada luz",
                  "[luces]", f"saturacion = {st['lights'][0]}", f"intensidad = {st['lights'][1]}"]
    luts_dir = dest / "luts"
    if luts_dir.is_dir():
        import shutil
        shutil.rmtree(luts_dir)
    if st["moods"]:
        luts_dir.mkdir()
        lines += ["", "# LUT segun el momento del lightshow de WoR (reparto propio; cambia el archivo de cada uno)",
                  "[momentos]", "fundido = 0.4"]
        for mood, lut in st["moods"].items():
            fname = st["mood_names"][mood].removeprefix("lut_").removesuffix("_dnc") + ".png"
            if not (luts_dir / fname).exists():
                lut_strip(lut).save(luts_dir / fname)
            lines.append(f'{mood} = "luts/{fname}"')
    (dest / "shaders.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"carpeta": str(dest), "nombre": shown, "oclusion_ambiental": st["ao"], "tonemap": st["tonemap"],
            "lut_propia": st["lut"] is not None, "momentos": sorted(st["moods"]),
            "luces": st["lights"]}
