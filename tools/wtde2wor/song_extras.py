"""Cosas extra en una cancion: modelos 3D, particulas y focos que aparecen y desaparecen a su tiempo.

Como funciona en el juego:
  - Los modelos propios van DENTRO del pak de la cancion (songs/<cancion>_song.pak.xen) como cualquier modelo del
    juego: un .tex (texturas) y un .skin/.mdl (malla) bajo models\\re_extras\\<cancion>\\<nombre>. El juego carga ese
    pak al empezar la cancion y lo descarga al salir, asi que los modelos entran y salen con ella.
  - <cancion>.extras.edfx (junto al pak) dice cuando y donde va cada cosa, con lineas "native" de EDFX. re-wor
    (native_fx.cpp) crea cada objeto con el propio motor (CreateFromStructure) cuando la cancion llega a su tiempo
    y lo destruye (Kill) al acabar su duracion. Los modelos del pak de la cancion ("song:...") ademas se quitan en
    pausa y al terminar, para que nunca sigan vivos cuando el juego descarga el pak.
  - El archivo del editor (<cancion>.edfx) no se toca: re-wor junta los dos.

Descripcion (JSON):
  {"objects": [
     {"model": "GH_Rockers/Silhouette_M.skin", "from": "global",          (copia el modelo al pak de la cancion)
      "t": 10.0, "dur": 20.0, "pos": [0, 0, 2], "yaw": 180},
     {"model": "GH_Rockers/Silhouette_M.skin", "t": 30, "dur": 5},        (sin "from": el que ya tiene el juego)
     {"pfx": "gp_fx_fireplume_01", "t": 12, "dur": 4, "pos": [2, 0, 0]},
     {"light": 0, "t": 12, "dur": 4, "pos": [0, 6, 0], "rgb": [1, 0.2, 0.1], "range": 10, "radius": 1.5},
     {"files": ["obj.mdl", "obj.tex"], "t": 0, "dur": 30, "quat": [0, 0, 0, 1]}     (modelo propio, wor_model.py)
   ],
   "shots": [{"t": 20, "dur": 4, "keys": [[0, px, py, pz, qx, qy, qz, qw, fov_h], ...]}],  (claves: s desde t)
   "fx": [{"type": "flash", "t": 30, "dur": 0.5, "amount": 1, "params": {"fin": 0}}]}
  t y dur en segundos de la cancion; pos en metros del escenario; yaw en grados. "from": "global" (zones/global.pak),
  "zona:<z_nombre>" (un escenario) o la ruta de un .pak.xen.

Uso:
  python tools/wtde2wor/song_extras.py <mod> <descripcion.json>
  python tools/wtde2wor/song_extras.py <mod> --quitar          (deja el pak y la cancion como estaban)
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from wor_pak import PakEntry, chnk, read_pak, write_pak  # noqa: E402
from wt_chart import qbkey  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "re-wor" / "assets" / "data"
BS = "\\"
T_TEX = qbkey(".tex")
MODEL_TYPES = {qbkey(".skin"), qbkey(".mdl")}
MAX_MODELS = 64


# Origen de los extras: cada uno tiene sus nombres y su .edfx, para que no se pisen
#   "x"  Blender (WoR Bridge) o un JSON a mano  -> <cancion>.extras.edfx
#   "s"  DE Studio (objetos 3D del editor)      -> <cancion>.studio.edfx
SOURCES = {"x": "extras", "s": "studio"}


def extra_name(song: str, i: int, src: str = "x") -> str:
    """Nombre corto de un modelo extra (unico: no puede coincidir con un modelo que el juego ya tenga cargado)."""
    return f"{src}_{song}_{i}"


def extra_path(song: str, i: int, ext: str, src: str = "x") -> str:
    """Ruta del recurso tal como la pide el objeto (Model = ...), sin el "models\\" del pak."""
    return f"re_extras{BS}{song}{BS}{extra_name(song, i, src)}{ext}"


def edfx_path(pak_path: Path, song: str, src: str = "x") -> Path:
    return pak_path.with_name(f"{song}.{SOURCES[src]}.edfx")


def _norm(path: str) -> str:
    return path.replace("/", BS)


def _source_pak(src: str) -> Path:
    if src == "global":
        return ASSETS / "zones" / "global.pak.xen"
    if src.startswith("zona:"):
        return ASSETS / "zones" / f"{src[5:]}.pak.xen"
    return Path(src)


def take_model(pak: bytes, model: str) -> tuple[PakEntry, PakEntry]:
    """(.tex, malla) de un modelo de un pak, buscado por su ruta (la del "Model" de los objetos del juego)."""
    ents = read_pak(pak)[0]
    key = qbkey("models" + BS + _norm(model))
    mesh = next((e for e in ents if e.fullname == key), None)
    if mesh is None or mesh.type not in MODEL_TYPES:
        raise KeyError(f"el pak no tiene el modelo models{BS}{_norm(model)}")
    tex = next((e for e in ents if e.fullname == mesh.parent and e.type == T_TEX), None)
    if tex is None:
        raise KeyError(f"{model}: no se encontraron sus texturas (.tex)")
    return tex, mesh


def _extra_keys(song: str, src: str = "x") -> set[int]:
    keys = set()
    for i in range(MAX_MODELS):
        for ext in (".tex", ".skin", ".mdl"):
            keys.add(qbkey("models" + BS + extra_path(song, i, ext, src)))
    return keys


def put_models(song_pak: bytes, song: str, models: list[tuple[PakEntry, PakEntry]], src: str = "x") -> bytes:
    """Pak de la cancion con estos modelos extra (quita los que hubiera de antes de ese origen). El resto de entradas
    queda igual y en el mismo orden; los modelos van al final, cada .tex justo antes de su malla, como en el juego."""
    ents, last, first = read_pak(song_pak)
    own = _extra_keys(song, src)
    ents = [e for e in ents if e.fullname not in own]
    ctx = qbkey(song)
    for i, (tex, mesh) in enumerate(models):
        ext = ".skin" if mesh.type == qbkey(".skin") else ".mdl"
        k_tex = qbkey("models" + BS + extra_path(song, i, ".tex", src))
        k_mesh = qbkey("models" + BS + extra_path(song, i, ext, src))
        name = qbkey(extra_name(song, i, src))
        ents.append(PakEntry(T_TEX, ctx, k_tex, name, 0, tex.flags, tex.data, 4096))
        ents.append(PakEntry(mesh.type, ctx, k_mesh, name, k_tex, mesh.flags, mesh.data, 4096))
    return write_pak(ents, header_area=first, last=last)


@dataclass
class Native:
    kind: str
    t_ms: int
    dur_ms: int
    pos: tuple[float, float, float]
    quat: tuple[float, float, float, float]
    rgb: tuple[float, float, float]
    v: tuple[float, float, float]
    asset: str
    keys: list = field(default_factory=list)   # [(ms de la cancion, pos, quat)]: movimiento (lineal entre claves)

    def line(self) -> str:
        n = lambda x: f"{x:.4f}".rstrip("0").rstrip(".") if x else "0"  # noqa: E731
        nums = [*self.pos, *self.quat, *self.rgb, *self.v]
        out = f"native {self.kind} {self.t_ms} {self.dur_ms} {' '.join(n(x) for x in nums)} {self.asset}"
        for t, p, q in self.keys:
            out += f"\nnkey {t} {' '.join(n(float(x)) for x in (*p, *q))}"
        return out


def yaw_quat(deg: float) -> tuple[float, float, float, float]:
    h = math.radians(deg) / 2
    return (0.0, math.sin(h), 0.0, math.cos(h))


def plan(song: str, spec: dict, src: str = "x") -> tuple[list[Native], list[tuple[str, str]]]:
    """Lineas native y modelos a copiar [(pak origen, modelo)] a partir de la descripcion."""
    natives, copies = [], []
    for o in spec.get("objects", []):
        t, dur = round(float(o.get("t", 0)) * 1000), round(float(o.get("dur", 5)) * 1000)
        if dur <= 0:
            raise ValueError(f"objeto con duracion {dur} ms: {o}")
        pos = tuple(float(x) for x in o.get("pos", (0, 0, 0)))
        q = tuple(float(x) for x in o["quat"]) if "quat" in o else yaw_quat(float(o.get("yaw", 0)))
        rgb = tuple(float(x) for x in o.get("rgb", (1, 1, 1)))
        # claves de movimiento: [segundos, x, y, z, qx, qy, qz, qw] (tiempo de la cancion), ordenadas
        keys = []
        for k in o.get("keys") or []:
            if len(k) != 8:
                raise ValueError(f"clave de movimiento con {len(k)} valores (se esperan 8)")
            keys.append((round(float(k[0]) * 1000), tuple(float(v) for v in k[1:4]), tuple(float(v) for v in k[4:8])))
        keys.sort(key=lambda k: k[0])
        n0 = len(natives)
        if "files" in o:
            pair = ("files", tuple(str(x) for x in o["files"]))
            if pair not in copies:
                copies.append(pair)
            asset = "song:" + extra_path(song, copies.index(pair), ".mdl", src)
            natives.append(Native("model", t, dur, pos, q, rgb, (0, 0, 0), asset))
        elif "model" in o:
            model = _norm(o["model"])
            if o.get("from"):
                pair = (o["from"], model)
                if pair not in copies:
                    copies.append(pair)
                i = copies.index(pair)
                ext = Path(model).suffix.lower()
                asset = "song:" + extra_path(song, i, ext, src)
            else:
                asset = model
            natives.append(Native("model", t, dur, pos, q, rgb, (0, 0, 0), asset))
        elif "pfx" in o:
            natives.append(Native("pfx", t, dur, pos, q, rgb, (0, 0, 0), o["pfx"]))
        elif "light" in o:
            v = (float(o.get("range", 8)), float(o.get("radius", 1.2)), float(o["light"]))
            natives.append(Native("light", t, dur, pos, q, rgb, v, "foco"))
        else:
            raise ValueError(f"objeto sin model, pfx ni light: {o}")
        for nat in natives[n0:]:
            nat.keys = keys
    if len(copies) > MAX_MODELS:
        raise ValueError(f"demasiados modelos distintos ({len(copies)}, maximo {MAX_MODELS})")
    return natives, copies


def edfx_text(song: str, natives: list[Native], extra: list[str] = ()) -> str:
    return "\n".join(["EDFX 1", f"song {song}", *(n.line() for n in natives), *extra]) + "\n"


def _n(x: float) -> str:
    return f"{x:.4f}".rstrip("0").rstrip(".") if x else "0"


def shot_lines(spec: dict) -> list[str]:
    """Tomas de camara: "shot <ms> <dur>" y sus claves "k <ms desde la toma> px py pz qx qy qz qw fov_h" (mundo
    de WoR; la camara mira a -Z, FOV horizontal en grados). Mientras dura la toma, la camara del juego es esta."""
    out = []
    for sh in spec.get("shots", []):
        t, dur = round(float(sh["t"]) * 1000), round(float(sh["dur"]) * 1000)
        keys = sh.get("keys") or []
        if dur <= 0 or not keys:
            raise ValueError(f"toma sin duracion o sin claves: t={sh.get('t')}")
        out.append(f"shot {t} {dur}")
        for k in keys:
            if len(k) != 9:
                raise ValueError(f"clave de camara con {len(k)} valores (se esperan 9)")
            out.append(f"k {round(float(k[0]) * 1000)} " + " ".join(_n(float(v)) for v in k[1:]))
    return out


# los que dibuja re-wor (edfx.cpp / native_fx.cpp)
FX_TYPES = {"letterbox", "vignette", "flash", "fadein", "fadeout", "bw", "sepia", "saturate", "contrast", "glow",
            "chroma", "blur", "shake", "strobe", "redflash", "dream", "night", "cold", "warm", "blackout", "scanlines",
            "grain", "vhs", "iris", "spotlight", "heartbeat", "confetti", "sparks", "snow", "rain", "lightning",
            "rainbow", "smoke", "lasers", "film", "pastel", "cyberpunk"}


def fx_lines(spec: dict) -> list[str]:
    """Efectos de imagen: "fx <tipo> <ms> <dur> <intensidad> [nombre=valor...]"."""
    out = []
    for f in spec.get("fx", []):
        kind = str(f["type"]).lower()
        if kind not in FX_TYPES:
            raise ValueError(f"efecto desconocido: {kind}")
        t, dur = round(float(f["t"]) * 1000), round(float(f["dur"]) * 1000)
        if dur <= 0:
            raise ValueError(f"efecto {kind} sin duracion")
        params = " ".join(f"{k}={_n(float(v))}" for k, v in (f.get("params") or {}).items())
        out.append(f"fx {kind} {t} {dur} {_n(float(f.get('amount', 1)))}" + (f" {params}" if params else ""))
    return out


def load_files(mdl: str, tex: str) -> tuple[PakEntry, PakEntry]:
    """(.tex, .mdl) de un modelo propio hecho con wor_model.py."""
    t = PakEntry(T_TEX, 0, 0, 0, 0, 0, Path(tex).read_bytes(), 4096)
    m = PakEntry(qbkey(".mdl"), 0, 0, 0, 0, 0, Path(mdl).read_bytes(), 4096)
    return t, m


def song_files(mod: Path) -> tuple[str, Path]:
    paks = sorted((mod / "data" / "songs").glob("*_song.pak.xen"))
    if len(paks) != 1:
        raise SystemExit(f"{mod}: se esperaba un *_song.pak.xen, hay {len(paks)}")
    return paks[0].name[: -len("_song.pak.xen")].lower(), paks[0]


def apply(mod: Path, spec: dict | None, backup_root: Path | None = None, src: str = "x") -> dict:
    """Escribe los modelos en el pak y <cancion>.extras.edfx. spec=None lo quita todo. Copia el pak original en
    backup_root/<cancion>/ la primera vez."""
    song, pak_path = song_files(mod)
    return apply_pak(pak_path, song, spec, backup_root, src)


def apply_pak(pak_path: Path, song: str, spec: dict | None, backup_root: Path | None = None, src: str = "x") -> dict:
    """Como apply, para un pak concreto (mods con varias canciones). src: origen ("x" Blender, "s" DE Studio)."""
    raw = pak_path.read_bytes()
    if backup_root is not None:
        b = backup_root / song / pak_path.name
        if not b.exists():
            b.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(pak_path, b)
    spec = spec or {}
    natives, copies = plan(song, spec, src)
    extra = shot_lines(spec) + fx_lines(spec)
    models = [load_files(*model) if src == "files" else take_model(_source_pak(src).read_bytes(), model)
              for src, model in copies]
    out = put_models(raw, song, models, src)
    pak_path.write_bytes(chnk(out) if raw[:4] == b"CHNK" else out)
    edfx = edfx_path(pak_path, song, src)
    if natives or extra:
        edfx.write_text(edfx_text(song, natives, extra), encoding="utf-8")
    elif edfx.exists():
        edfx.unlink()
    return {"song": song, "models": len(models), "objects": len(natives), "shots": len(spec.get("shots", [])),
            "fx": len(spec.get("fx", [])), "edfx": str(edfx) if natives or extra else ""}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mod", help="carpeta del mod de la cancion (o su nombre dentro de re-wor/mods)")
    ap.add_argument("spec", nargs="?", help="descripcion JSON")
    ap.add_argument("--quitar", action="store_true", help="quita los extras de la cancion")
    ap.add_argument("--respaldo", default=str(ROOT / "re-wor" / "user_backups" / "song_extras"))
    a = ap.parse_args(argv)
    mod = Path(a.mod) if Path(a.mod).is_dir() else ROOT / "re-wor" / "mods" / a.mod
    if not a.quitar and not a.spec:
        ap.error("falta la descripcion JSON (o --quitar)")
    spec = None if a.quitar else json.loads(Path(a.spec).read_text(encoding="utf-8"))
    r = apply(mod, spec, Path(a.respaldo))
    print(f"{r['song']}: {r['models']} modelos en el pak, {r['objects']} objetos con tiempo, {r['shots']} tomas, "
          f"{r['fx']} efectos", r["edfx"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
