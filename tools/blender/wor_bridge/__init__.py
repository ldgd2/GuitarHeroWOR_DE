"""WoR Bridge: de Blender a una cancion de Guitar Hero: Warriors of Rock (re-wor).

Modelas en Blender y el addon lo pasa al juego, dentro de la cancion que elijas:
  - Mallas: modelos 3D del juego (uno por material). Aparecen y desaparecen en los segundos que pongas; con
    "Teletransporte" saltan a la posicion de cada clave de animacion.
  - Empties: particulas del juego (fuego, chispas, humo...). Focos de Blender: focos del juego con haz.
  - Camaras: cada marcador de la linea de tiempo con camara asignada (Ctrl+B en el marcador) es una toma.
  - Efectos: marcadores con nombre "fx <tipo> <segundos> [intensidad]", p. ej. "fx flash 0.5" o "fx fadeout 2".
El fotograma 0 es el segundo 0 de la cancion ("Cargar audio" pone las pistas de la cancion para sincronizar).

Los modelos usan el material del juego "textura x color de vertice" sin luces: el color base o la textura del
Principled BSDF y el atributo de color activo (pinta o hornea ahi las sombras).

La conversion la hace el Python del proyecto (tools/wtde2wor/blender_bridge.py), no el de Blender.
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import bpy
import numpy as np
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty
from mathutils import Matrix, Quaternion

bl_info = {
    "name": "WoR Bridge",
    "author": "re-wor",
    "version": (1, 0, 0),
    "blender": (4, 2, 0),
    "location": "Vista 3D > Barra lateral > WoR",
    "description": "Exporta modelos, particulas, focos, camaras y efectos a canciones de Warriors of Rock",
    "category": "Import-Export",
}

REF_COLLECTION = "WoR referencia"
SQ = math.sqrt(0.5)
Q_AXES = Quaternion((SQ, -SQ, 0.0, 0.0))            # ejes de Blender (Z arriba) -> WoR (Y arriba)
Q_SPOT = Quaternion((1.0, 0.0, 0.0), math.pi / 2)    # el haz del motor va por +Z local


# ---------------------------------------------------------------- coordenadas
def to_wor(v) -> list[float]:
    return [v[0], v[2], -v[1]]


def quat_obj(q: Quaternion) -> Quaternion:
    """Giro de un objeto (sus vertices tambien pasan a WoR): el mismo giro con los ejes cambiados."""
    return Quaternion((q.w, q.x, q.z, -q.y))


def xyzw(q: Quaternion) -> list[float]:
    return [q.x, q.y, q.z, q.w]


def srgb(c: float) -> float:
    c = max(0.0, min(1.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def fps(scene) -> float:
    return scene.render.fps / scene.render.fps_base


# ---------------------------------------------------------------- proyecto
def addon_prefs():
    a = bpy.context.preferences.addons.get(__package__)
    return a.preferences if a else None


def project_root() -> Path | None:
    p = addon_prefs()
    for cand in (p.root if p else "", os.environ.get("WOR_ROOT", ""), str(Path(__file__).resolve().parents[3])):
        if cand and (Path(bpy.path.abspath(cand)) / "tools" / "wtde2wor" / "blender_bridge.py").exists():
            return Path(bpy.path.abspath(cand))
    return None


def python_exe() -> str:
    p = addon_prefs()
    return (p.python if p and p.python else "") or "python"


_cache: dict[str, list] = {}


def _mods(self, context):
    root = project_root()
    items = []
    if root:
        mods = root / "re-wor" / "mods"
        for pak in sorted(mods.glob("songs/*/*/data/*_song.pak.xen")):      # mods/songs/<juego>/<cancion>/data
            d = pak.parents[1]
            items.append((str(d), f"{d.name} ({d.parent.name})", str(pak)))
        for pak in sorted(mods.glob("*/data/songs/*_song.pak.xen")):        # mods antiguos, de una sola cancion
            if not pak.parents[2].name.startswith("_"):
                items.append((str(pak.parents[2]), pak.parents[2].name, str(pak)))
    _cache["mods"] = items or [("", "(no hay mods de cancion)", "")]
    return _cache["mods"]


def _zones(self, context):
    root = project_root()
    items = []
    if root:
        paks = sorted((root / "re-wor" / "assets" / "data" / "zones").glob("z_*.pak.xen"), key=lambda p: p.name.lower())
        paks += sorted((root / "re-wor" / "mods").glob("*/data/zones/z_*.pak.xen"), key=lambda p: p.name.lower())
        for p in paks:
            if "_gfx" in p.name.lower() or "_sfx" in p.name.lower():
                continue
            items.append((str(p), p.name.split(".")[0] + ("" if "assets" in p.parts else f" ({p.parents[2].name})"), ""))
    _cache["zones"] = items or [("", "(no hay escenarios)", "")]
    return _cache["zones"]


def _pfx(self, context):
    if "pfx" not in _cache:
        items = []
        root = project_root()
        cat = root / "DEStudio" / "web" / "src" / "camera" / "native_catalog.js" if root else None
        if cat and cat.exists():
            txt = cat.read_text(encoding="utf-8")
            fav = re.findall(r'"id":\s*"([^"]+)",\s*"label":\s*"([^"]+)"', txt)
            seen = {i for i, _ in fav}
            items = [(i, lab, i) for i, lab in fav]
            m = re.search(r"PFX_ALL\s*=\s*\[(.*?)\]", txt, re.S)
            if m:
                items += [(i, i, i) for i in re.findall(r'"([^"]+)"', m.group(1)) if i not in seen]
        _cache["pfx"] = items or [("gp_fx_fireplume_01", "Columna de fuego", "")]
    return _cache["pfx"]


HOUSINGS = [("0", "Foco con destello", ""), ("1", "Solo haz con destello", ""), ("2", "Foco clasico", ""),
            ("3", "Foco de granero", ""), ("4", "Foco de cuenco", ""), ("5", "Destello de momento", ""),
            ("6", "Foco pequeno", ""), ("7", "Solo haz", "")]


class WorPrefs(bpy.types.AddonPreferences):
    bl_idname = __package__
    root: StringProperty(name="Carpeta del proyecto", subtype="DIR_PATH",
                         description="Carpeta GuitarHeroWOR_DE (la que tiene re-wor y tools)")
    python: StringProperty(name="Python", default="python",
                           description="Python del proyecto (con numpy y Pillow)")

    def draw(self, context):
        self.layout.prop(self, "root")
        self.layout.prop(self, "python")
        if not project_root():
            self.layout.label(text="No se encuentra tools/wtde2wor/blender_bridge.py en esa carpeta", icon="ERROR")


class WorSceneProps(bpy.types.PropertyGroup):
    mod: EnumProperty(name="Cancion", items=_mods, description="Mod de la cancion que recibe los extras")
    zone: EnumProperty(name="Escenario", items=_zones, description="Escenario de referencia para colocar las cosas")
    cameras: BoolProperty(name="Exportar camaras", default=True,
                          description="Los marcadores con camara asignada son tomas de camara en el juego")
    cam_rate: IntProperty(name="Claves por segundo", default=15, min=2, max=60)
    report: StringProperty(default="")


class WorObjectProps(bpy.types.PropertyGroup):
    enabled: BoolProperty(name="Exportar a WoR", default=False)
    start: FloatProperty(name="Aparece (s)", default=0.0, min=0.0, precision=2)
    dur: FloatProperty(name="Duracion (s)", default=10.0, min=0.05, precision=2)
    teleport: BoolProperty(name="Teletransporte en cada clave", default=True,
                           description="En cada clave de animacion el objeto salta a su nueva posicion")
    pfx: EnumProperty(name="Particulas", items=_pfx)
    housing: EnumProperty(name="Carcasa", items=HOUSINGS, default="2")


# ---------------------------------------------------------------- animacion
def fcurves(obj):
    ad = obj.animation_data
    act = ad.action if ad else None
    if act is None:
        return []
    try:
        legacy = list(act.fcurves)
        if legacy:
            return legacy
    except AttributeError:
        pass
    out = []
    slot = getattr(ad, "action_slot", None)
    for layer in getattr(act, "layers", []):
        for strip in layer.strips:
            cb = strip.channelbag(slot) if slot is not None and hasattr(strip, "channelbag") else None
            bags = [cb] if cb else list(getattr(strip, "channelbags", []))
            for b in bags:
                out += list(b.fcurves)
    return out


def key_times(obj, scene) -> list[float]:
    f = fps(scene)
    ts = set()
    for fc in fcurves(obj):
        if fc.data_path.split(".")[-1] in ("location", "rotation_euler", "rotation_quaternion", "rotation_axis_angle"):
            ts.update(k.co.x / f for k in fc.keyframe_points)
    return sorted(ts)


def set_time(scene, t: float):
    fr = t * fps(scene)
    scene.frame_set(int(math.floor(fr)), subframe=fr - math.floor(fr))


def segments(obj, scene) -> list[dict]:
    """Tramos [t, t+dur) con la pose del objeto al empezar cada uno."""
    w = obj.wor
    t0, t1 = w.start, w.start + w.dur
    cuts = [t for t in key_times(obj, scene) if t0 < t < t1] if w.teleport else []
    bounds = [t0] + cuts + [t1]
    out = []
    for a, b in zip(bounds, bounds[1:]):
        set_time(scene, a)
        loc, rot, _ = obj.matrix_world.decompose()
        out.append({"t": round(a, 4), "dur": round(b - a, 4), "pos": to_wor(loc), "rot": rot.copy()})
    return out


# ---------------------------------------------------------------- mallas
def _find_image(sock, depth=0):
    if depth > 8 or not sock.is_linked:
        return None
    node = sock.links[0].from_node
    if node.type == "TEX_IMAGE" and node.image:
        return node.image
    for inp in node.inputs:
        img = _find_image(inp, depth + 1)
        if img:
            return img
    return None


def material_look(mat):
    """(imagen o None, color difuso sRGB)."""
    if mat is None:
        return None, (1.0, 1.0, 1.0, 1.0)
    if mat.use_nodes and mat.node_tree:
        for node in mat.node_tree.nodes:
            if node.type == "BSDF_PRINCIPLED":
                base = node.inputs.get("Base Color")
                img = _find_image(base) if base else None
                if img:
                    return img, (1.0, 1.0, 1.0, 1.0)
                c = base.default_value if base else (1, 1, 1, 1)
                return None, (srgb(c[0]), srgb(c[1]), srgb(c[2]), 1.0)
    c = mat.diffuse_color
    return None, (srgb(c[0]), srgb(c[1]), srgb(c[2]), 1.0)


def save_image(img, path: Path) -> Path:
    """La imagen como PNG/JPEG (tal cual si ya lo es)."""
    if img.packed_file and img.packed_file.data[:4] in (b"\x89PNG", b"\xff\xd8\xff\xe0", b"\xff\xd8\xff\xe1"):
        out = path.with_suffix(".png" if img.packed_file.data[:4] == b"\x89PNG" else ".jpg")
        out.write_bytes(img.packed_file.data)
        return out
    src = Path(bpy.path.abspath(img.filepath)) if img.filepath else None
    if src and src.is_file() and src.suffix.lower() in (".png", ".jpg", ".jpeg"):
        out = path.with_suffix(src.suffix.lower())
        shutil.copyfile(src, out)
        return out
    out = path.with_suffix(".png")
    img.save_render(str(out))
    return out


def mesh_parts(obj, depsgraph, work: Path, tag: str) -> list[dict]:
    """Una parte por material: .npz con vertices por esquina (posicion con la escala del objeto, en WoR)."""
    ev = obj.evaluated_get(depsgraph)
    me = ev.to_mesh()
    try:
        me.calc_loop_triangles()
        nl, nt = len(me.loops), len(me.loop_triangles)
        if not nt:
            return []
        _, _, scale = obj.matrix_world.decompose()
        S = np.diag(np.array(scale, dtype=np.float64))
        nS = np.linalg.inv(S).T if all(abs(s) > 1e-9 for s in scale) else np.eye(3)
        co = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", co)
        lv = np.empty(nl, np.int32)
        me.loops.foreach_get("vertex_index", lv)
        ln = np.empty(nl * 3, np.float32)
        if hasattr(me, "corner_normals"):
            me.corner_normals.foreach_get("vector", ln)
        else:
            me.calc_normals_split()
            me.loops.foreach_get("normal", ln)
        uv = np.zeros(nl * 2, np.float32)
        if me.uv_layers.active:
            me.uv_layers.active.data.foreach_get("uv", uv)
        col = np.ones((nl, 4), np.float32)
        ca = me.color_attributes.active_color if hasattr(me.color_attributes, "active_color") else None
        if ca is not None and ca.domain in ("CORNER", "POINT"):
            prop = "color_srgb" if hasattr(ca.data[0], "color_srgb") else "color"
            raw = np.empty(len(ca.data) * 4, np.float32)
            ca.data.foreach_get(prop, raw)
            raw = raw.reshape(-1, 4)
            col = raw if ca.domain == "CORNER" else raw[lv]
        tl = np.empty(nt * 3, np.int32)
        me.loop_triangles.foreach_get("loops", tl)
        tl = tl.reshape(-1, 3)
        mi = np.empty(nt, np.int32)
        me.loop_triangles.foreach_get("material_index", mi)

        pos = (co.reshape(-1, 3)[lv].astype(np.float64)) @ S.T
        nor = ln.reshape(-1, 3).astype(np.float64) @ nS.T
        nor /= np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-9)
        axes = lambda a: np.stack([a[:, 0], a[:, 2], -a[:, 1]], axis=1).astype(np.float32)  # noqa: E731
        pos, nor = axes(pos), axes(nor)
        uv = uv.reshape(-1, 2)
        parts = []
        for m in sorted(set(mi.tolist())):
            tris = tl[mi == m]
            used, inv = np.unique(tris.reshape(-1), return_inverse=True)
            name = f"{tag}_m{m}"
            npz = work / f"{name}.npz"
            np.savez(npz, pos=pos[used], normal=nor[used], color=col[used].astype(np.float32),
                     uv=uv[used].astype(np.float32), tris=inv.reshape(-1, 3).astype(np.uint32))
            mat = obj.material_slots[m].material if m < len(obj.material_slots) else None
            img, diffuse = material_look(mat)
            part = {"npz": npz.name, "image": None, "diffuse": list(diffuse)}
            if img is not None:
                part["image"] = save_image(img, work / name).name
            parts.append(part)
        return parts
    finally:
        ev.to_mesh_clear()


# ---------------------------------------------------------------- camaras y efectos
def camera_hfov(cam, scene) -> float:
    d = cam.data
    rx, ry = scene.render.resolution_x * scene.render.pixel_aspect_x, scene.render.resolution_y * scene.render.pixel_aspect_y
    if d.sensor_fit == "VERTICAL" or (d.sensor_fit == "AUTO" and ry > rx):
        return math.degrees(2 * math.atan(math.tan(d.angle_y / 2) * rx / ry))
    return math.degrees(d.angle_x)


def shots(scene, rate: int) -> list[dict]:
    f = fps(scene)
    marks = sorted((m for m in scene.timeline_markers if m.camera), key=lambda m: m.frame)
    spans = []
    for i, m in enumerate(marks):
        end = marks[i + 1].frame if i + 1 < len(marks) else scene.frame_end
        if end > m.frame:
            spans.append((m.camera, m.frame / f, end / f))
    if not spans and scene.camera:
        spans.append((scene.camera, max(0, scene.frame_start) / f, scene.frame_end / f))
    out = []
    for cam, a, b in spans:
        keys, n = [], max(1, int(math.ceil((b - a) * rate)))
        for i in range(n + 1):
            t = min(b, a + i / rate)
            set_time(scene, t)
            loc, rot, _ = cam.matrix_world.decompose()
            q = Q_AXES @ rot
            keys.append([round(t - a, 4), *to_wor(loc), *xyzw(q), camera_hfov(cam, scene)])
        out.append({"t": round(a, 4), "dur": round(b - a, 4), "keys": keys})
    return out


FX_RE = re.compile(r"^fx\s+([a-z]+)\s+([0-9]*\.?[0-9]+)(?:\s+([0-9]*\.?[0-9]+))?\s*$", re.I)


def fx_markers(scene) -> tuple[list[dict], list[str]]:
    out, bad = [], []
    for m in scene.timeline_markers:
        if not m.name.lower().startswith("fx"):
            continue
        g = FX_RE.match(m.name.strip())
        if not g:
            bad.append(m.name)
            continue
        out.append({"type": g.group(1).lower(), "t": round(m.frame / fps(scene), 4), "dur": float(g.group(2)),
                    "amount": float(g.group(3) or 1)})
    return out, bad


# ---------------------------------------------------------------- trabajo
def in_reference(obj) -> bool:
    return any(c.name == REF_COLLECTION for c in obj.users_collection)


def build_job(context, mod: str, work: Path) -> tuple[dict, list[str]]:
    scene = context.scene
    deps = context.evaluated_depsgraph_get()
    frame = scene.frame_current
    job = {"mod": mod, "meshes": [], "natives": [], "shots": [], "fx": []}
    warns = []
    try:
        for i, obj in enumerate(o for o in scene.objects if o.wor.enabled and not in_reference(o)):
            segs = segments(obj, scene)
            if obj.type == "MESH":
                parts = mesh_parts(obj, deps, work, f"o{i}")
                if not parts:
                    warns.append(f"{obj.name}: sin caras")
                    continue
                for s in segs:
                    s["quat"] = xyzw(quat_obj(s.pop("rot")))
                job["meshes"].append({"name": obj.name, "parts": parts, "segments": segs})
            elif obj.type == "LIGHT":
                d = obj.data
                rng = d.cutoff_distance if getattr(d, "use_custom_distance", False) else 10.0
                ang = d.spot_size if d.type == "SPOT" else math.radians(40)
                for s in segs:
                    q = quat_obj(s.pop("rot")) @ Q_SPOT
                    job["natives"].append({"light": int(obj.wor.housing), "t": s["t"], "dur": s["dur"], "pos": s["pos"],
                                           "quat": xyzw(q), "rgb": list(d.color), "range": rng,
                                           "radius": max(0.1, rng * math.tan(ang / 2))})
            elif obj.type == "EMPTY":
                for s in segs:
                    job["natives"].append({"pfx": obj.wor.pfx, "t": s["t"], "dur": s["dur"], "pos": s["pos"],
                                           "quat": xyzw(quat_obj(s.pop("rot")))})
            else:
                warns.append(f"{obj.name}: tipo {obj.type} no se exporta (mallas, empties y focos)")
        if scene.wor.cameras:
            job["shots"] = shots(scene, scene.wor.cam_rate)
        job["fx"], bad = fx_markers(scene)
        warns += [f"marcador '{b}': se esperaba 'fx <tipo> <segundos> [intensidad]'" for b in bad]
    finally:
        scene.frame_set(frame)
    return job, warns


def run_bridge(job: dict, work: Path) -> dict:
    root = project_root()
    if root is None:
        return {"ok": False, "error": "No se encuentra el proyecto: ponlo en las preferencias del addon"}
    path = work / "job.json"
    path.write_text(json.dumps(job), encoding="utf-8")
    try:
        r = subprocess.run([python_exe(), str(root / "tools" / "wtde2wor" / "blender_bridge.py"), str(path)],
                           cwd=str(root), capture_output=True, text=True, encoding="utf-8", timeout=900)
    except (OSError, subprocess.TimeoutExpired) as ex:
        return {"ok": False, "error": f"no se pudo lanzar Python ({python_exe()}): {ex}"}
    for line in r.stdout.splitlines():
        if line.startswith("WOR_BRIDGE_REPORT "):
            return json.loads(line[len("WOR_BRIDGE_REPORT "):])
    return {"ok": False, "error": (r.stdout + r.stderr)[-600:] or "sin respuesta"}


def summary(rep: dict, warns: list[str]) -> str:
    if not rep.get("ok"):
        return "Error: " + rep.get("error", "?")
    if rep.get("removed"):
        return f"Quitado de {rep['song']}"
    w = list(warns) + rep.get("warnings", [])
    s = (f"{rep['song']}: {rep['models']} modelos, {rep['objects']} objetos, {rep['shots']} tomas, {rep['fx']} efectos"
         f" (pak {rep.get('pak_mb', 0)} MB)")
    return s + ("  |  " + "  |  ".join(w) if w else "")


# ---------------------------------------------------------------- operadores
class WOR_OT_export(bpy.types.Operator):
    bl_idname = "wor.export"
    bl_label = "Exportar a la cancion"
    bl_description = "Convierte los objetos marcados, las camaras y los efectos y los mete en la cancion"

    def execute(self, context):
        mod = context.scene.wor.mod
        if not mod:
            self.report({"ERROR"}, "Elige la cancion")
            return {"CANCELLED"}
        work = Path(tempfile.mkdtemp(prefix="wor_bridge_"))
        try:
            job, warns = build_job(context, mod, work)
            rep = run_bridge(job, work)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        context.scene.wor.report = summary(rep, warns)
        self.report({"INFO"} if rep.get("ok") else {"ERROR"}, context.scene.wor.report[:300])
        return {"FINISHED"} if rep.get("ok") else {"CANCELLED"}


class WOR_OT_remove(bpy.types.Operator):
    bl_idname = "wor.remove"
    bl_label = "Quitar de la cancion"
    bl_description = "Deja la cancion como estaba (sin modelos, camaras ni efectos de Blender)"

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        mod = context.scene.wor.mod
        if not mod:
            return {"CANCELLED"}
        work = Path(tempfile.mkdtemp(prefix="wor_bridge_"))
        try:
            rep = run_bridge({"mod": mod, "remove": True}, work)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        context.scene.wor.report = summary(rep, [])
        self.report({"INFO"} if rep.get("ok") else {"ERROR"}, context.scene.wor.report)
        return {"FINISHED"}


class WOR_OT_load_audio(bpy.types.Operator):
    bl_idname = "wor.load_audio"
    bl_label = "Cargar audio de la cancion"
    bl_description = "Pone las pistas .mp3 de la cancion en el editor de video desde el fotograma 0"

    def execute(self, context):
        scene = context.scene
        mod = Path(scene.wor.mod) if scene.wor.mod else None
        mp3 = sorted([*(mod / "data").glob("*.mp3"), *(mod / "data" / "music").glob("*.mp3")]) if mod else []
        if not mp3:
            self.report({"ERROR"}, "Esta cancion no tiene pistas .mp3 en data")
            return {"CANCELLED"}
        se = scene.sequence_editor or scene.sequence_editor_create()
        strips = getattr(se, "strips", None) or se.sequences
        for s in [s for s in strips if s.name.startswith("wor_")]:
            strips.remove(s)
        end = 0
        for ch, p in enumerate(mp3, start=1):
            s = strips.new_sound(f"wor_{p.stem}", str(p), ch, 0)
            end = max(end, s.frame_final_end)
        scene.frame_start = 0
        scene.frame_end = max(scene.frame_end, end)
        scene.sync_mode = "AUDIO_SYNC"
        self.report({"INFO"}, f"{len(mp3)} pistas, {end / fps(scene):.0f} s")
        return {"FINISHED"}


class WOR_OT_import_zone(bpy.types.Operator):
    bl_idname = "wor.import_zone"
    bl_label = "Importar escenario"
    bl_description = "Trae la geometria del escenario como referencia para colocar las cosas (no se exporta)"

    def execute(self, context):
        zone = context.scene.wor.zone
        root = project_root()
        if not zone or root is None:
            self.report({"ERROR"}, "Elige el escenario (y la carpeta del proyecto en las preferencias)")
            return {"CANCELLED"}
        out = root / "re-wor" / "cache" / "blender_bridge" / "escenarios"
        r = subprocess.run([python_exe(), str(root / "tools" / "wtde2wor" / "scene_to_obj.py"), zone, str(out),
                            "--sin-blend"], cwd=str(root), capture_output=True, text=True, timeout=900)
        obj = out / (Path(zone).name.split(".")[0] + ".obj")
        if not obj.exists():
            self.report({"ERROR"}, (r.stdout + r.stderr)[-300:] or "no se pudo convertir el escenario")
            return {"CANCELLED"}
        coll = bpy.data.collections.get(REF_COLLECTION) or bpy.data.collections.new(REF_COLLECTION)
        if coll.name not in context.scene.collection.children:
            context.scene.collection.children.link(coll)
        before = set(bpy.data.objects)
        bpy.ops.wm.obj_import(filepath=str(obj), forward_axis="NEGATIVE_Z", up_axis="Y")
        for o in set(bpy.data.objects) - before:
            for c in list(o.users_collection):
                c.objects.unlink(o)
            coll.objects.link(o)
            o.hide_select = True
            o.hide_render = True
        self.report({"INFO"}, f"{len(set(bpy.data.objects) - before)} piezas del escenario")
        return {"FINISHED"}


class WOR_OT_set_time(bpy.types.Operator):
    bl_idname = "wor.set_time"
    bl_label = "Usar el fotograma actual"
    bl_description = "Pone el inicio o el final del objeto en el fotograma actual"
    which: StringProperty()

    def execute(self, context):
        w = context.object.wor
        t = context.scene.frame_current / fps(context.scene)
        if self.which == "start":
            end = w.start + w.dur
            w.start = t
            w.dur = max(0.05, end - t)
        else:
            w.dur = max(0.05, t - w.start)
        return {"FINISHED"}


# ---------------------------------------------------------------- paneles
class WOR_PT_song(bpy.types.Panel):
    bl_label = "Cancion"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "WoR"

    def draw(self, context):
        lay = self.layout
        w = context.scene.wor
        if project_root() is None:
            lay.label(text="Pon la carpeta del proyecto en las preferencias del addon", icon="ERROR")
            return
        lay.prop(w, "mod")
        lay.operator("wor.load_audio", icon="SOUND")
        box = lay.box()
        box.prop(w, "zone")
        box.operator("wor.import_zone", icon="IMPORT")
        box = lay.box()
        box.prop(w, "cameras")
        if w.cameras:
            box.prop(w, "cam_rate")
        lay.label(text=f"Fotograma 0 = segundo 0  ({fps(context.scene):.0f} fps)", icon="TIME")
        row = lay.row(align=True)
        row.scale_y = 1.4
        row.operator("wor.export", icon="EXPORT")
        lay.operator("wor.remove", icon="TRASH")
        if w.report:
            box = lay.box()
            for chunk in w.report.split("  |  "):
                box.label(text=chunk[:90])


class WOR_PT_object(bpy.types.Panel):
    bl_label = "Objeto"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "WoR"

    @classmethod
    def poll(cls, context):
        return context.object is not None and context.object.type in ("MESH", "EMPTY", "LIGHT")

    def draw(self, context):
        lay = self.layout
        obj = context.object
        w = obj.wor
        if in_reference(obj):
            lay.label(text="Parte del escenario de referencia (no se exporta)", icon="INFO")
            return
        lay.prop(w, "enabled")
        if not w.enabled:
            return
        kind = {"MESH": "Modelo 3D", "EMPTY": "Particulas del juego", "LIGHT": "Foco del juego"}[obj.type]
        lay.label(text=kind, icon={"MESH": "MESH_DATA", "EMPTY": "PARTICLES", "LIGHT": "LIGHT_SPOT"}[obj.type])
        if obj.type == "EMPTY":
            lay.prop(w, "pfx")
        elif obj.type == "LIGHT":
            lay.prop(w, "housing")
        col = lay.column(align=True)
        row = col.row(align=True)
        row.prop(w, "start")
        row.operator("wor.set_time", text="", icon="TRIA_LEFT_BAR").which = "start"
        row = col.row(align=True)
        row.prop(w, "dur")
        row.operator("wor.set_time", text="", icon="TRIA_RIGHT_BAR").which = "end"
        lay.prop(w, "teleport")
        if obj.type == "MESH":
            sx = obj.matrix_world.to_scale()
            if min(sx) < 0:
                lay.label(text="Escala negativa: aplica la escala (Ctrl+A)", icon="ERROR")


CLASSES = (WorPrefs, WorSceneProps, WorObjectProps, WOR_OT_export, WOR_OT_remove, WOR_OT_load_audio,
           WOR_OT_import_zone, WOR_OT_set_time, WOR_PT_song, WOR_PT_object)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.wor = PointerProperty(type=WorSceneProps)
    bpy.types.Object.wor = PointerProperty(type=WorObjectProps)


def unregister():
    del bpy.types.Object.wor
    del bpy.types.Scene.wor
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
