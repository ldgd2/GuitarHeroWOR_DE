"""Puente Blender -> Warriors of Rock: el addon "WoR Bridge" (tools/blender/wor_bridge) exporta la escena a un
trabajo (JSON + mallas .npz + imagenes) y esto lo convierte en cosas del juego para una cancion:

  - cada objeto de malla -> modelos .mdl/.tex de WoR (wor_model.py), uno por material y trozo de 65535 vertices,
    metidos en el pak de la cancion; aparecen y desaparecen a su tiempo (y se "teletransportan" en cada clave)
  - empties de particulas y focos -> objetos nativos del juego (fuego, chispas, focos con haz)
  - camaras (marcadores de la linea de tiempo) -> tomas de camara de EDFX
  - marcadores "fx <tipo> <segundos> [intensidad]" -> efectos de imagen (fundidos, destellos, sobreexposicion...)

Todo pasa por song_extras.apply (respaldo del pak original, <cancion>.extras.edfx).

Trabajo (JSON):
  {"mod": "<carpeta del mod>",
   "meshes": [{"name": "Puente", "parts": [{"npz": "p0.npz", "image": "p0.png" | null, "diffuse": [r, g, b, a]}],
               "segments": [{"t": 0, "dur": 30, "pos": [x, y, z], "quat": [x, y, z, w]}]}],
   "natives": [ objetos de song_extras ("pfx" / "light") ],
   "shots": [...], "fx": [...]}
  .npz: pos (n,3) f32 y normal (n,3) f32 ya en coordenadas de WoR, color (n,4) f32, uv (n,2) f32, tris (m,3) u32.

Uso:  python tools/wtde2wor/blender_bridge.py <trabajo.json>        (escribe un informe JSON en la salida)
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import song_extras as X  # noqa: E402
import wor_model as W  # noqa: E402
from wt_chart import qbkey  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "re-wor" / "cache" / "blender_bridge"
PAK_WARN = 24 * 1024 * 1024      # el pak de la cancion se carga entero en memoria: avisa si crece mucho


def load_mesh(npz: Path) -> W.Mesh:
    import numpy as np
    with np.load(npz) as z:
        pos, nor, col, uv, tris = (z[k] for k in ("pos", "normal", "color", "uv", "tris"))
    if not (len(pos) == len(nor) == len(col) == len(uv)) or tris.ndim != 2 or tris.shape[1] != 3:
        raise ValueError(f"{npz.name}: arrays de tamano distinto")
    return W.Mesh([tuple(map(float, p)) for p in pos], [tuple(map(float, n)) for n in nor],
                  [tuple(map(float, c)) for c in col], [tuple(map(float, t)) for t in uv],
                  [tuple(map(int, t)) for t in tris])


def build(job: dict, base: Path) -> tuple[dict, list[str]]:
    """Spec de song_extras + avisos. Escribe los .mdl/.tex en la cache del puente."""
    mod = Path(job["mod"])
    song, _ = X.song_files(mod)
    out = CACHE / song
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    objects, warns = [], []
    k = 0
    for m in job.get("meshes", []):
        segs = m.get("segments") or []
        if not segs:
            warns.append(f"{m['name']}: sin tiempo en la cancion, no se exporta")
            continue
        for pi, part in enumerate(m.get("parts", [])):
            mesh = load_mesh(base / part["npz"])
            img = (base / part["image"]).read_bytes() if part.get("image") else W.white_png()
            chunks = W.split_mesh(mesh)
            if len(chunks) > 1:
                warns.append(f"{m['name']}: parte {pi} partida en {len(chunks)} modelos (limite de 65535 vertices)")
            for ci, ch in enumerate(chunks):
                name = f"x_{song}_{k}"
                tex_key = qbkey(f"{name}_tex")
                mdl = out / f"{name}.mdl"
                tex = out / f"{name}.tex"
                mdl.write_bytes(W.build_mdl(ch, name, tex_key, tuple(part.get("diffuse") or (1, 1, 1, 1))))
                tex.write_bytes(W.build_tex([(tex_key, img)]))
                for s in segs:
                    objects.append({"files": [str(mdl), str(tex)], "t": s["t"], "dur": s["dur"],
                                    "pos": s["pos"], "quat": s["quat"]})
                k += 1
    objects += job.get("natives", [])
    return {"objects": objects, "shots": job.get("shots", []), "fx": job.get("fx", [])}, warns


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if len(argv) != 1:
        print(__doc__)
        return 2
    path = Path(argv[0])
    report = {"ok": False}
    try:
        job = json.loads(path.read_text(encoding="utf-8"))
        mod = Path(job["mod"])
        if job.get("remove"):
            r = X.apply(mod, None, ROOT / "re-wor" / "user_backups" / "song_extras")
            report = {"ok": True, "removed": True, **r}
        else:
            spec, warns = build(job, path.parent)
            r = X.apply(mod, spec, ROOT / "re-wor" / "user_backups" / "song_extras")
            _, pak = X.song_files(mod)
            size = pak.stat().st_size
            if size > PAK_WARN:
                warns.append(f"el pak de la cancion ocupa {size / 1048576:.1f} MB: puede no caber en memoria")
            report = {"ok": True, **r, "pak_mb": round(size / 1048576, 2), "warnings": warns}
    except Exception as ex:   # el addon muestra el error
        import traceback
        report = {"ok": False, "error": f"{type(ex).__name__}: {ex}", "trace": traceback.format_exc()}
    print("WOR_BRIDGE_REPORT " + json.dumps(report, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
