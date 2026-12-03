"""Prueba del addon WoR Bridge dentro de Blender (sin ventana), sobre una COPIA temporal de un mod de cancion:

  blender --background --factory-startup --python tools/blender/tests/test_wor_bridge.py

Monta una escena (cubo con textura y dos materiales que se teletransporta, empty de fuego, foco, camara con
marcador y un marcador de efecto), la exporta con el addon y comprueba el pak y el .extras.edfx resultantes.
Termina con WOR_BRIDGE_TEST OK o WOR_BRIDGE_TEST FAIL.
"""
import math
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(ROOT / "tools" / "wtde2wor"))


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)


def main():
    import wor_bridge
    wor_bridge.register()
    src = next(m for m in (ROOT / "re-wor" / "mods" / n for n in ("last_christmas", "i_dont_love_you"))
               if list((m / "data" / "songs").glob("*_song.pak.xen")))
    tmp = Path(tempfile.mkdtemp(prefix="wor_bridge_test_"))
    try:
        mod = tmp / src.name
        (mod / "data" / "songs").mkdir(parents=True)
        pak = next((src / "data" / "songs").glob("*_song.pak.xen"))
        shutil.copy2(pak, mod / "data" / "songs" / pak.name)
        song = pak.name[: -len("_song.pak.xen")]

        bpy.ops.wm.read_factory_settings(use_empty=True)
        sc = bpy.context.scene
        sc.render.fps = 30
        sc.frame_end = 300

        bpy.ops.mesh.primitive_cube_add(size=2.0, location=(1.0, 2.0, 1.0))
        cube = bpy.context.active_object
        cube.scale = (2.0, 1.0, 1.0)
        img = bpy.data.images.new("tex_prueba", 32, 32)
        img.pixels = [0.9, 0.1, 0.1, 1.0] * (32 * 32)
        m1 = bpy.data.materials.new("rojo")
        m1.use_nodes = True
        bsdf = m1.node_tree.nodes["Principled BSDF"]
        tn = m1.node_tree.nodes.new("ShaderNodeTexImage")
        tn.image = img
        m1.node_tree.links.new(tn.outputs["Color"], bsdf.inputs["Base Color"])
        m2 = bpy.data.materials.new("azul")
        m2.use_nodes = True
        m2.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.0, 0.0, 1.0, 1.0)
        cube.data.materials.append(m1)
        cube.data.materials.append(m2)
        for i, p in enumerate(cube.data.polygons):
            p.material_index = 0 if i < 3 else 1
        cube.wor.enabled = True
        cube.wor.start, cube.wor.dur = 1.0, 8.0
        cube.keyframe_insert("location", frame=0)
        cube.location = (-3.0, 0.0, 0.0)
        cube.keyframe_insert("location", frame=120)          # salta en el segundo 4
        for fc in wor_bridge.fcurves(cube):
            for k in fc.keyframe_points:
                k.interpolation = "CONSTANT"

        bpy.ops.object.empty_add(location=(0.0, 0.0, 0.0))
        fire = bpy.context.active_object
        fire.wor.enabled = True
        fire.wor.pfx = "gp_fx_fireplume_01"
        fire.wor.start, fire.wor.dur = 2.0, 3.0

        bpy.ops.object.light_add(type="SPOT", location=(0.0, 0.0, 6.0))
        spot = bpy.context.active_object
        spot.data.color = (1.0, 0.5, 0.0)
        spot.wor.enabled = True
        spot.wor.start, spot.wor.dur = 0.0, 5.0

        bpy.ops.object.camera_add(location=(0.0, -10.0, 1.5), rotation=(math.radians(90), 0.0, 0.0))
        cam = bpy.context.active_object
        mk = sc.timeline_markers.new("toma1", frame=30)
        mk.camera = cam
        sc.timeline_markers.new("toma_fin", frame=90).camera = cam
        sc.timeline_markers.new("fx flash 0.5", frame=60)
        sc.timeline_markers.new("fx algo mal", frame=70)

        work = tmp / "work"
        work.mkdir()
        job, warns = wor_bridge.build_job(bpy.context, str(mod), work)
        check(len(job["meshes"]) == 1 and len(job["meshes"][0]["parts"]) == 2, f"partes: {job['meshes']}")
        segs = job["meshes"][0]["segments"]
        check([(s["t"], s["dur"]) for s in segs] == [(1.0, 3.0), (4.0, 5.0)], f"tramos: {segs}")
        # Blender (1, 2, 1) -> WoR (1, 1, -2); la segunda clave (-3, 0, 0) -> (-3, 0, 0)
        check([round(v, 3) for v in segs[0]["pos"]] == [1.0, 1.0, -2.0], f"posicion: {segs[0]['pos']}")
        check([round(v, 3) for v in segs[1]["pos"]] == [-3.0, 0.0, 0.0], f"teletransporte: {segs[1]['pos']}")
        check(any(p["image"] for p in job["meshes"][0]["parts"]), "la textura no se exporto")
        check(sorted(n.get("pfx", "light") for n in job["natives"]) == ["gp_fx_fireplume_01", "light"], job["natives"])
        check(len(job["shots"]) == 2 and job["shots"][0]["t"] == 1.0, f"tomas: {[(s['t'], s['dur']) for s in job['shots']]}")
        k0 = job["shots"][0]["keys"][0]
        # camara en (0,-10,1.5) mirando a +Y de Blender -> en WoR mira a -Z desde (0, 1.5, 10): cuaternion identidad
        check([round(v, 3) for v in k0[1:4]] == [0.0, 1.5, 10.0], f"camara pos: {k0}")
        check(abs(abs(k0[7]) - 1.0) < 1e-3, f"camara giro: {k0[4:8]}")
        check(job["fx"] == [{"type": "flash", "t": 2.0, "dur": 0.5, "amount": 1.0}], job["fx"])
        check(any("algo mal" in w for w in warns), warns)

        rep = wor_bridge.run_bridge(job, work)
        check(rep.get("ok"), rep)
        check((rep["models"], rep["shots"], rep["fx"]) == (2, 2, 1), rep)
        edfx = (mod / "data" / "songs" / f"{song}.extras.edfx").read_text(encoding="utf-8").splitlines()
        check(sum(1 for x in edfx if x.startswith("native model")) == 4, edfx)    # 2 materiales x 2 tramos
        check(sum(1 for x in edfx if x.startswith("shot ")) == 2, edfx)
        check(any(x.startswith("fx flash 2000 500 1") for x in edfx), edfx)

        import song_extras as X
        from wor_pak import read_pak
        from wt_chart import qbkey
        ents = read_pak((mod / "data" / "songs" / pak.name).read_bytes())[0]
        for i in range(2):
            key = qbkey("models\\" + X.extra_path(song, i, ".mdl"))
            check(any(e.fullname == key for e in ents), f"falta el modelo {i} en el pak")
        rep2 = wor_bridge.run_bridge({"mod": str(mod), "remove": True}, work)
        check(rep2.get("ok") and not (mod / "data" / "songs" / f"{song}.extras.edfx").exists(), rep2)
        check(pak.read_bytes() == (src / "data" / "songs" / pak.name).read_bytes(), "se toco el mod real")
        print("WOR_BRIDGE_TEST OK", rep)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


try:
    main()
except Exception:
    traceback.print_exc()
    print("WOR_BRIDGE_TEST FAIL")
