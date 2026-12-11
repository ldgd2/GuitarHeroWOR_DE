"""Conversor directo de mallas animadas .msb (DJ Hero) a .skin.xen + .tex.xen de Warriors of Rock.

Lee la tabla de esqueleto embebida de 176 bytes por hueso y los pesos reales de cada vertice
sin pasar por .obj, convierte del sistema derecho (-Z frente) de DJ Hero al izquierdo (+Z frente)
de WoR, mapea los huesos de DJ Hero a GH_Rocker_Male (0..92) y re-posa suavemente los brazos
de T-pose (0 grados) a la pose de reposo de WoR (-45 grados).
"""
from __future__ import annotations

import hashlib
import io
import math
import re
from functools import reduce
from pathlib import Path

from gh_suite.formats.charts.wt_chart import qbkey
from gh_suite.formats.freestyle_ui.msb_mesh import MsbBone, MsbMesh, parse_msb_mesh
from gh_suite.formats.graphics import gh_scene
from gh_suite.formats.graphics import wor_model as W

DJ_BONE_EXACT: dict[str, int] = {
    "hips": 1,
    "spine": 2,
    "spine1": 3,
    "spine2": 4,
    "spine3": 4,
    "neck": 5,
    "neck1": 5,
    "head": 6,
    "head_end": 6,
    "headphone": 6,
    "padleft": 6,
    "band": 6,
    "padright": 6,
    "jaw": 63,
    "jaw_end": 63,
    "lefteye": 64,
    "lefteye_end": 64,
    "righteye": 65,
    "righteye_end": 65,
    "eyelid_left": 66,
    "eyelid_right": 67,
    "brow_left": 72,
    "brow_right": 73,
    "cheek_left": 77,
    "cheek_blow_left": 77,
    "cheek_right": 78,
    "cheek_blow_right": 78,
    "mouth_bottom_left": 85,
    "mouth_bottom_right": 86,
    "mouth_top_left": 89,
    "mouth_corner_left": 89,
    "mouth_sneer_left": 89,
    "mouth_top_right": 90,
    "mouth_corner_right": 90,
    "mouth_sneer_right": 90,
    "tongue": 92,
    "leftshoulder": 7,
    "leftarm": 8,
    "leftarmtwist_top": 21,
    "leftarmtwist_node": 21,
    "leftarmtwist_mid": 23,
    "leftforearm": 9,
    "leftelbow": 9,
    "leftforearmtwist_mid": 9,
    "leftforearmtwist_bottom": 27,
    "lefthand": 10,
    "rightshoulder": 11,
    "rightarm": 12,
    "rightarmtwist_top": 22,
    "rightarmtwist_node": 22,
    "rightarmtwist_mid": 24,
    "rightforearm": 13,
    "rightelbow": 13,
    "rightforearmtwist_mid": 13,
    "rightforearmtwist_bottom": 28,
    "righthand": 14,
    "leftupleg": 15,
    "leftleg_twist": 15,
    "leftleg": 16,
    "leftknee": 16,
    "leftfoot": 17,
    "lefttoebase": 25,
    "lefttoebase_end": 25,
    "rightupleg": 18,
    "rightleg_twist": 18,
    "rightleg": 19,
    "rightknee": 19,
    "rightfoot": 20,
    "righttoebase": 26,
    "righttoebase_end": 26,
    "leftassbone": 29,
    "rightassbone": 30,
}

_LEFT_ARM_WOR = {8, 9, 10, 21, 23, 27}
_RIGHT_ARM_WOR = {12, 13, 14, 22, 24, 28}


def map_dj_bone(bone: MsbBone, scale: float = 0.01) -> int:
    clean = re.sub(r"^(01_|02_)", "", bone.name.strip()).lower()
    if clean in DJ_BONE_EXACT:
        return DJ_BONE_EXACT[clean]
    if clean.startswith("lefthand"):
        return 10
    if clean.startswith("righthand"):
        return 14
    if "hair" in clean or "hat" in clean or "helmet" in clean or "ear" in clean:
        return 6
    y_m = bone.joint_pos[1] * scale
    if y_m >= 1.48:
        return 6
    if y_m >= 1.12:
        return 4
    if y_m >= 0.92:
        return 2
    return 1


def _skinning_valid(parsed: MsbMesh, tolerance: float = 0.01) -> bool:
    """True si las posiciones son finitas y los pesos/huesos de casi todos los vertices tienen sentido."""
    if not parsed.positions:
        return False
    if not parsed.bones:
        return True     # huesos por posicion; los triangulos con vertices no finitos se saltan al convertir
    if any(not math.isfinite(c) for p in parsed.positions for c in p):
        return False
    nb = len(parsed.bones)
    bad = 0
    for bs, ws in zip(parsed.bone_indices, parsed.bone_weights):
        if any(not math.isfinite(w) or w < -0.01 or w > 1.01 for w in ws) or any(
                b >= nb for b, w in zip(bs, ws) if w > 0.001):
            bad += 1
    return bad <= tolerance * len(parsed.positions)


def _solid_png(rgba: tuple[int, int, int, int], size: int = 4) -> bytes:
    from PIL import Image

    b = io.BytesIO()
    Image.new("RGBA", (size, size), rgba).save(b, "PNG")
    return b.getvalue()


def _png_bytes(p: Path) -> bytes:
    from PIL import Image

    # Sin alfa: en las texturas de DJ Hero el alfa no es opacidad (brillo/mascaras) y en WoR dejaba el personaje
    # transparente a trozos. Opaca, la textura va ademas en DXT1 (la mitad de memoria).
    b = io.BytesIO()
    with Image.open(p) as im:
        im.convert("RGB").convert("RGBA").save(b, "PNG")
    return b.getvalue()


def _arm_pivots(bones: tuple[MsbBone, ...], used_dj_bones: set[int], scale: float, cx: float) -> tuple[tuple[float, float], tuple[float, float]]:
    left_piv = (0.17, 1.48)
    right_piv = (-0.17, 1.48)
    for b in bones:
        if used_dj_bones and b.index not in used_dj_bones:
            continue
        clean = re.sub(r"^(01_|02_)", "", b.name.strip()).lower()
        if clean == "leftarm":
            left_piv = ((b.joint_pos[0] - cx) * scale, b.joint_pos[1] * scale)
        elif clean == "rightarm":
            right_piv = ((b.joint_pos[0] - cx) * scale, b.joint_pos[1] * scale)
    return left_piv, right_piv


def _rot_z(vx: float, vy: float, vz: float, cos_a: float, sin_a: float) -> tuple[float, float, float]:
    return (vx * cos_a - vy * sin_a, vx * sin_a + vy * cos_a, vz)


def _rot_z_pivot(
    px: float,
    py: float,
    pz: float,
    piv_x: float,
    piv_y: float,
    cos_a: float,
    sin_a: float,
) -> tuple[float, float, float]:
    dx, dy = px - piv_x, py - piv_y
    return (piv_x + dx * cos_a - dy * sin_a, piv_y + dx * sin_a + dy * cos_a, pz)


# articulaciones de DJ Hero que fijan el esqueleto propio (hueso de WoR de cada una)
_DJ_JOINTS = {"hips": 1, "spine": 2, "spine1": 3, "spine2": 4, "neck": 5, "head": 6,
              "leftshoulder": 7, "leftarm": 8, "leftforearm": 9, "lefthand": 10,
              "rightshoulder": 11, "rightarm": 12, "rightforearm": 13, "righthand": 14,
              "leftupleg": 15, "leftleg": 16, "leftfoot": 17, "lefttoebase": 25,
              "rightupleg": 18, "rightleg": 19, "rightfoot": 20, "righttoebase": 26,
              "jaw": 63, "lefteye": 64, "righteye": 65}


def _dj_joints(bones, used: set[int], scale: float, cx: float, cz: float) -> dict[int, tuple[float, float, float]]:
    """Articulaciones del esqueleto de DJ Hero en el espacio de la malla convertida (metros, +Z al frente).
    Daft Punk lleva dos esqueletos (01_, 02_) en el mismo .msb: vale el de los huesos que usa la malla."""
    from collections import Counter

    pref = Counter(re.match(r"^(0[12]_)?", b.name.strip()).group(0) for b in bones if b.index in used)
    want = pref.most_common(1)[0][0] if pref else ""
    out: dict[int, tuple[float, float, float]] = {}
    for b in bones:
        name = b.name.strip()
        if want and not name.startswith(want):
            continue
        w = _DJ_JOINTS.get(re.sub(r"^(01_|02_)", "", name).lower())
        if w is not None and w not in out:
            x, y, z = b.joint_pos
            out[w] = ((x - cx) * scale, y * scale, -(z - cz) * scale)
    return out


def _transfer_cloth_weights(parsed_all: dict[int, "MsbMesh | None"]) -> dict[int, "MsbMesh | None"]:
    """Las piezas de tela/ropa de DJ Hero (mangas, sudaderas, pelo...) no traen pesos (el juego las simula). Cada
    vertice sin pesos toma los del vertice con pesos mas cercano de las demas piezas del personaje (el cuerpo),
    traduciendo los huesos por nombre."""
    import dataclasses

    import numpy as np

    def clean(n: str) -> str:
        return re.sub(r"^(01_|02_)", "", n.strip()).lower()

    pos, idx_names, wts = [], [], []
    for p in parsed_all.values():
        if p is None or not p.bones or not p.weighted:
            continue
        names = {b.index: clean(b.name) for b in p.bones}
        for i, ok in enumerate(p.weighted):
            if not ok:
                continue
            ws = p.bone_weights[i]
            if not all(math.isfinite(w) and -0.01 <= w <= 1.01 for w in ws) or not all(map(math.isfinite, p.positions[i])):
                continue
            pos.append(p.positions[i])
            idx_names.append(tuple(names.get(b, "") for b in p.bone_indices[i]))
            wts.append(ws)
    if not pos:
        return parsed_all
    donors = np.asarray(pos, dtype=np.float64)
    out = dict(parsed_all)
    for k, p in parsed_all.items():
        if p is None or not p.bones or not p.weighted or all(p.weighted):
            continue
        by_name = {clean(b.name): b.index for b in p.bones}
        bi, bw = list(p.bone_indices), list(p.bone_weights)
        todo = [i for i, ok in enumerate(p.weighted) if not ok and all(map(math.isfinite, p.positions[i]))]
        for s in range(0, len(todo), 512):
            chunk = todo[s:s + 512]
            q = np.asarray([p.positions[i] for i in chunk], dtype=np.float64)
            near = np.argmin(((q[:, None, :] - donors[None, :, :]) ** 2).sum(axis=2), axis=1)
            for i, d in zip(chunk, near):
                bi[i] = tuple(by_name.get(n, 0) for n in idx_names[d])
                bw[i] = wts[d]
        out[k] = dataclasses.replace(p, bone_indices=tuple(bi), bone_weights=tuple(bw),
                                     weighted=tuple(True for _ in p.weighted))
    return out


def msb_meshes_to_wor_skin(
    msb_items: list[tuple[str, bytes, dict[str, Path], set[int] | None, bool]],
    skin_out: Path,
    *,
    scale: float = 0.01,
    arm_angle_deg: float = 45.0,
    generic_ske: bytes | None = None,
) -> tuple[Path, Path]:
    """Convierte uno o varios .msb [(stem, raw_msb, tex_map, submesh_indices, center_xz)] en un unico .skin.xen + .tex.xen.

    Con generic_ske (el GH_Rocker_Male/Female de WoR) escribe ademas <malla>.ske.xen: el esqueleto propio del
    personaje (ske.fit_to_joints con sus articulaciones) y la malla se queda en su pose (T-pose). Sin el, la malla
    se re-posa al esqueleto generico girando los brazos (aproximado: codos y manos no encajan)."""
    rotate_arms = generic_ske is None
    joints: dict[int, tuple[float, float, float]] = {}
    normal_key = qbkey("re_flat_normal_tex")
    spec_key = qbkey("re_gray_spec_tex")
    tex_entries: list[tuple[int, bytes]] = [
        (normal_key, _solid_png((128, 128, 255, 255))),
        (spec_key, _solid_png((128, 128, 128, 255))),
    ]
    seen_keys: set[int] = {normal_key, spec_key}
    scenes: list[bytes] = []

    rad = math.radians(arm_angle_deg)
    cos_l, sin_l = math.cos(-rad), math.sin(-rad)  # brazo izq (+X) baja -45 grados
    cos_r, sin_r = math.cos(rad), math.sin(rad)    # brazo der (-X) baja +45 grados

    limpio = lambda s: re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_") or "modelo"  # noqa: E731

    parsed_all: dict[int, MsbMesh | None] = {}
    for i, item in enumerate(msb_items):
        try:
            parsed_all[i] = parse_msb_mesh(item[1])
        except ValueError:
            parsed_all[i] = None
    parsed_all = _transfer_cloth_weights(parsed_all)

    for item_i, (stem, raw_msb, tex_map, submesh_indices, center_xz) in enumerate(msb_items):
        parsed = parsed_all.get(item_i)
        if parsed is None:
            continue
        if not _skinning_valid(parsed):
            # piezas de tela/pelo con otro formato de vertice (djam_hair, *_armsleeve...): parse_msb_mesh las lee
            # con pesos NaN o fuera de rango y huesos inexistentes -> triangulos sueltos por todo el cuerpo
            continue
        tex_lookup = {k.lower(): v for k, v in tex_map.items()}
        selected = [
            (sm, tris)
            for sm, tris in zip(parsed.submeshes, parsed.triangles_by_submesh)
            if tris and (submesh_indices is None or sm.index in submesh_indices)
        ]
        if not selected:
            continue

        used_verts = {vi for _, tris in selected for a, b, c in tris for vi in (a, b, c)}
        used_dj_bones = {b for vi in used_verts for b, w in zip(parsed.bone_indices[vi], parsed.bone_weights[vi]) if w > 0.01}

        cx, cz = 0.0, 0.0
        if center_xz and used_verts:
            # Centrar respecto a Hips si existe entre los huesos usados, si no caja media
            hips = [
                b for b in parsed.bones
                if b.index in used_dj_bones and re.sub(r"^(01_|02_)", "", b.name.strip()).lower() == "hips"
            ]
            if hips:
                cx, cz = hips[0].joint_pos[0], hips[0].joint_pos[2]
            else:
                xs = [parsed.positions[i][0] for i in used_verts]
                zs = [parsed.positions[i][2] for i in used_verts]
                cx = (min(xs) + max(xs)) * 0.5
                cz = (min(zs) + max(zs)) * 0.5

        dj_to_wor = {b.index: map_dj_bone(b, scale) for b in parsed.bones}
        if generic_ske is not None and not joints and parsed.bones:
            joints = _dj_joints(parsed.bones, used_dj_bones, scale, cx, cz)
        has_embedded_bones = bool(parsed.bones)
        left_piv, right_piv = _arm_pivots(parsed.bones, used_dj_bones, scale, cx)

        for sm, tris in selected:
            mat_idx = sm.material_index
            png = W.white_png()
            tex_i = mat_idx
            if mat_idx < len(parsed.material_textures) and parsed.material_textures[mat_idx]:
                tex_i = parsed.material_textures[mat_idx][0]      # pasada 0: el color
            if tex_i < len(parsed.textures):
                tstem = Path(parsed.textures[tex_i]).stem.lower()
                if tstem in tex_lookup and tex_lookup[tstem].is_file():
                    png = _png_bytes(tex_lookup[tstem])

            m = W.Mesh()
            v_remap: dict[int, int] = {}
            for a, b, c in tris:
                if any(not math.isfinite(x) for vi in (a, b, c)
                       for x in (*parsed.positions[vi], *parsed.normals[vi], *parsed.uvs[vi])):
                    continue
                # Invertir orden (a, c, b) porque z -> -z invierte la orientacion
                tri_new = []
                for vi in (a, c, b):
                    if vi not in v_remap:
                        v_remap[vi] = len(m.pos)
                        rx, ry, rz = parsed.positions[vi]
                        px = (rx - cx) * scale
                        py = ry * scale
                        pz = -(rz - cz) * scale
                        nx, ny, nz = parsed.normals[vi]
                        nx, ny, nz = nx, ny, -nz
                        tx, ty, tz = parsed.tangents[vi]
                        tx, ty, tz = tx, ty, -tz

                        if has_embedded_bones:
                            raw_bs = parsed.bone_indices[vi]
                            raw_ws = parsed.bone_weights[vi]
                            raw_ws = [w if math.isfinite(w) and 0.0 <= w <= 1.01 else 0.0 for w in raw_ws]
                            wsum = sum(w for w in raw_ws if w > 0.0) or 1.0
                            bx_p = by_p = bz_p = 0.0
                            bx_n = by_n = bz_n = 0.0
                            bx_t = by_t = bz_t = 0.0
                            w_bones: list[int] = []
                            w_vals: list[float] = []
                            for db, dw in zip(raw_bs, raw_ws):
                                if dw <= 0.001:
                                    continue
                                nw = dw / wsum
                                wb = dj_to_wor.get(db, 1)
                                w_bones.append(wb)
                                w_vals.append(nw)
                                if rotate_arms and wb in _LEFT_ARM_WOR:
                                    qx, qy, qz = _rot_z_pivot(px, py, pz, left_piv[0], left_piv[1], cos_l, sin_l)
                                    rnx, rny, rnz = _rot_z(nx, ny, nz, cos_l, sin_l)
                                    rtx, rty, rtz = _rot_z(tx, ty, tz, cos_l, sin_l)
                                elif rotate_arms and wb in _RIGHT_ARM_WOR:
                                    qx, qy, qz = _rot_z_pivot(px, py, pz, right_piv[0], right_piv[1], cos_r, sin_r)
                                    rnx, rny, rnz = _rot_z(nx, ny, nz, cos_r, sin_r)
                                    rtx, rty, rtz = _rot_z(tx, ty, tz, cos_r, sin_r)
                                else:
                                    qx, qy, qz = px, py, pz
                                    rnx, rny, rnz = nx, ny, nz
                                    rtx, rty, rtz = tx, ty, tz
                                bx_p += nw * qx; by_p += nw * qy; bz_p += nw * qz  # noqa: E702
                                bx_n += nw * rnx; by_n += nw * rny; bz_n += nw * rnz  # noqa: E702
                                bx_t += nw * rtx; by_t += nw * rty; bz_t += nw * rtz  # noqa: E702
                            if not w_bones:
                                w_bones, w_vals = [1], [1.0]
                                bx_p, by_p, bz_p = px, py, pz
                                bx_n, by_n, bz_n = nx, ny, nz
                                bx_t, by_t, bz_t = tx, ty, tz
                            m.pos.append((bx_p, by_p, bz_p))
                            m.normal.append((bx_n, by_n, bz_n))
                            m.tangent.append((bx_t, by_t, bz_t))
                            m.bones.append(tuple(w_bones))
                            m.weights.append(tuple(w_vals))
                        else:
                            wb = W._assign_wor_bone(px, py, pz)
                            if rotate_arms and wb in _LEFT_ARM_WOR:
                                px, py, pz = _rot_z_pivot(px, py, pz, 0.17, 1.48, cos_l, sin_l)
                                nx, ny, nz = _rot_z(nx, ny, nz, cos_l, sin_l)
                                tx, ty, tz = _rot_z(tx, ty, tz, cos_l, sin_l)
                            elif rotate_arms and wb in _RIGHT_ARM_WOR:
                                px, py, pz = _rot_z_pivot(px, py, pz, -0.17, 1.48, cos_r, sin_r)
                                nx, ny, nz = _rot_z(nx, ny, nz, cos_r, sin_r)
                                tx, ty, tz = _rot_z(tx, ty, tz, cos_r, sin_r)
                            m.pos.append((px, py, pz))
                            m.normal.append((nx, ny, nz))
                            m.tangent.append((tx, ty, tz))
                            m.bones.append((wb,))
                            m.weights.append((1.0,))

                        m.color.append((1.0, 1.0, 1.0, 1.0))
                        m.uv.append(parsed.uvs[vi])
                    tri_new.append(v_remap[vi])
                m.tris.append((tri_new[0], tri_new[1], tri_new[2]))

            if not m.tris:
                continue
            for part_idx, chunk_m in enumerate(W.split_mesh(m)):
                part_name = f"{limpio(stem)}_sm{sm.index}_{part_idx}"
                # una textura por imagen distinta (las piezas que comparten pagina del traje la comparten)
                tkey = qbkey(f"{limpio(skin_out.stem)}_{hashlib.sha1(png).hexdigest()[:12]}_tex")
                scenes.append(W.build_rigged_skin(chunk_m, part_name, tkey, normal_key, spec_key))
                if tkey not in seen_keys:
                    seen_keys.add(tkey)
                    tex_entries.append((tkey, png))

    if not scenes:
        raise ValueError(f"{skin_out.name}: ninguna sub-malla valida en .msb")

    merged_skin = reduce(gh_scene.merge_scenes, scenes)
    skin_out.parent.mkdir(parents=True, exist_ok=True)
    if not skin_out.name.lower().endswith(".skin.xen"):
        skin_out = skin_out.with_name(f"{skin_out.stem}.skin.xen")
    tex_out = skin_out.with_name(skin_out.name[: -len(".skin.xen")] + ".tex.xen")
    skin_out.write_bytes(merged_skin)
    max_tex_bytes = max(512_000, 5_100_000 - len(merged_skin))
    tex_bytes = b""
    for msz in (1024, 512, 256, 128):
        tex_bytes = W.build_tex(tex_entries, max_size=msz)
        if len(tex_bytes) <= max_tex_bytes:
            break
    tex_out.write_bytes(tex_bytes)
    if generic_ske is not None and 1 in joints and 6 in joints:
        from gh_suite.formats.animation import ske as ske_mod

        ske_out = skin_out.with_name(skin_out.name[: -len(".skin.xen")] + ".ske.xen")
        ske_out.write_bytes(ske_mod.fit_to_joints(generic_ske, joints))
    return skin_out, tex_out
