"""DJ Hero ``FSG*`` (``.msb``) 3D mesh parser and ``.obj`` / ``.mtl`` exporter."""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass
from pathlib import Path

from .msb import FSG_STAR_MAGIC

_MAT_NAME_RE = re.compile(rb"[A-Za-z0-9_]{3,40}Mat[A-Za-z0-9_]*")
_MAT_STRIDE = 0x138
_SUBMESH_RECORD_SIZE = 28


@dataclass(frozen=True)
class MsbSubmesh:
    """Single submesh entry inside an ``FSG*`` mesh payload."""

    index: int
    tri_count: int
    vert_count: int
    vertex_flags: int
    first_index: int
    first_vertex: int
    material_index: int


@dataclass(frozen=True)
class MsbBone:
    """Single 176-byte bone record embedded inside a skinned ``.msb`` file."""

    index: int
    name: str
    joint_pos: tuple[float, float, float]


@dataclass(frozen=True)
class MsbMesh:
    """Parsed ``FSG*`` 3D mesh with textures, submeshes, vertices, triangles, and optional skinning."""

    textures: tuple[str, ...]
    shaders: tuple[str, ...]
    submeshes: tuple[MsbSubmesh, ...]
    positions: tuple[tuple[float, float, float], ...]
    uvs: tuple[tuple[float, float], ...]
    normals: tuple[tuple[float, float, float], ...]
    triangles_by_submesh: tuple[tuple[tuple[int, int, int], ...], ...]
    vertex_stride: int
    bones: tuple[MsbBone, ...] = ()
    bone_indices: tuple[tuple[int, int, int, int], ...] = ()
    bone_weights: tuple[tuple[float, float, float, float], ...] = ()
    tangents: tuple[tuple[float, float, float], ...] = ()
    weighted: tuple[bool, ...] = ()   # por vertice: True si trae sus pesos (las piezas de tela no)
    # por material: indices en `textures` de cada pasada (0 color, 1 normal/especular, ...)
    material_textures: tuple[tuple[int, ...], ...] = ()


def _read_fsg_chunks(data: bytes) -> dict[int, bytes]:
    if len(data) < 0x20 or data[:4] != FSG_STAR_MAGIC:
        raise ValueError("Not a valid FSG* .msb file")
    section_count = struct.unpack_from(">I", data, 12)[0]
    chunks: dict[int, bytes] = {}
    off = 0x20
    for _ in range(section_count):
        if off + 32 > len(data):
            break
        chunk_type, size, padded_size = struct.unpack_from(">3I", data, off)
        payload_start = off + 32
        chunks[chunk_type] = data[payload_start : payload_start + size]
        off = payload_start + padded_size
    return chunks


def _parse_string_list(payload: bytes) -> tuple[str, ...]:
    if len(payload) < 4:
        return ()
    count = struct.unpack_from(">I", payload, 0)[0]
    out: list[str] = []
    off = 4
    for _ in range(count):
        if off + 4 > len(payload):
            break
        slen = struct.unpack_from(">I", payload, off)[0]
        off += 4
        raw = payload[off : off + slen].split(b"\x00", 1)[0]
        out.append(raw.decode("ascii", errors="replace").replace("\\", "/"))
        off += slen
    return tuple(out)


def _material_textures(data: bytes) -> tuple[tuple[int, ...], ...]:
    """Cada registro de material (0x138 bytes, empieza por su nombre) lleva en +0x20 un byte por pasada con el indice
    de su textura en la lista de texturas, y en +0x28 el numero de pasadas."""
    out = []
    for m in _MAT_NAME_RE.finditer(data[: min(len(data), 0x8000)]):
        o = m.start()
        n = struct.unpack_from(">I", data, o + 0x28)[0] if o + 0x2C <= len(data) else 0
        out.append(tuple(data[o + 0x20: o + 0x20 + n]) if 0 < n <= 8 else ())
    return tuple(out)


def _find_submeshes(data: bytes) -> tuple[MsbSubmesh, ...]:
    mats = list(_MAT_NAME_RE.finditer(data[: min(len(data), 0x8000)]))
    if not mats:
        raise ValueError("No material records found in .msb")
    table_off = mats[-1].start() + _MAT_STRIDE
    if table_off + 4 > len(data):
        raise ValueError("Truncated submesh table in .msb")
    count = struct.unpack_from(">I", data, table_off)[0]
    if count == 0 or count > 4096:
        raise ValueError(f"Implausible submesh count {count} at 0x{table_off:x}")
    submeshes: list[MsbSubmesh] = []
    off = table_off + 4
    for idx in range(count):
        _, tri_cnt, vert_cnt, flags, first_idx, first_vert, mat_idx = struct.unpack_from(">7I", data, off)
        submeshes.append(
            MsbSubmesh(
                index=idx,
                tri_count=tri_cnt,
                vert_count=vert_cnt,
                vertex_flags=flags,
                first_index=first_idx,
                first_vertex=first_vert,
                material_index=mat_idx,
            )
        )
        off += _SUBMESH_RECORD_SIZE
    return tuple(submeshes)


_HAS_WEIGHTS = 0x01000000   # el vertice lleva 4 pesos half + 4 indices de hueso tras la posicion


def _stride_for_submesh(flags: int, fallback_stride: int) -> int:
    # 0x1xxxxxxx: posicion, [pesos + huesos si 0x01000000], normal, N juegos de UV, tangente.
    # Las piezas de tela/ropa (mangas, sudaderas, pelo...) no llevan pesos: 12 bytes menos por vertice.
    if flags & 0x10000000:
        uv_sets = (flags >> 20) & 0xF
        if uv_sets >= 1:
            return 36 + uv_sets * 8 + (12 if flags & _HAS_WEIGHTS else 0)
    if (flags & 0x0FFFFFFF) == 0x01186400:
        return 48
    if (flags & 0x0FFFFFFF) == 0x00186400:
        return 36
    return fallback_stride


def _find_index_buffer_start(
    data: bytes,
    search_from: int,
    submeshes: tuple[MsbSubmesh, ...],
) -> tuple[int, int]:
    """Locate the contiguous ``uint16_be`` index buffer and verify vertex buffer end."""
    last = submeshes[-1]
    total_indices = last.first_index + last.tri_count * 3
    total_verts = last.first_vertex + last.vert_count
    pos = search_from
    while True:
        hit = data.find(b"\x00\x00\x00\x01\x00\x02", pos)
        if hit == -1:
            break
        vb_start = hit + total_indices * 2
        if vb_start < len(data):
            vb_len = len(data) - vb_start
            # Check explicit per-submesh stride first
            last_stride = _stride_for_submesh(last.vertex_flags, 0)
            if last_stride:
                end_off = vb_start + (last.first_vertex + last.vert_count) * last_stride
                if end_off <= len(data) and (len(data) - end_off) < 1024:
                    return hit, last_stride
            stride = vb_len // max(1, total_verts)
            if stride in (32, 36, 40, 44, 48, 52, 56, 60, 64, 68, 72, 80) and (vb_len - stride * total_verts) < 1024:
                return hit, stride
        pos = hit + 2
    raise ValueError("Could not locate FSG* index/vertex buffer boundary")


def _uv_and_normal_offsets(stride: int) -> tuple[int, int | None]:
    if stride in (56, 64, 72, 80, 88):
        return 0x24, 0x18
    if stride == 48:
        return 0x28, 0x18
    if stride == 36:
        return 0x1C, None
    return max(12, stride - 8), None


def _parse_embedded_bones(data: bytes, submeshes: tuple[MsbSubmesh, ...], idx_start: int) -> tuple[MsbBone, ...]:
    mats = list(_MAT_NAME_RE.finditer(data[: min(len(data), 0x8000)]))
    if not mats:
        return ()
    sm_end = mats[-1].start() + _MAT_STRIDE + 4 + len(submeshes) * _SUBMESH_RECORD_SIZE
    if idx_start <= sm_end or (idx_start - sm_end) % 176 != 0:
        return ()
    nbones = (idx_start - sm_end) // 176
    out: list[MsbBone] = []
    for b in range(nbones):
        bo = sm_end + b * 176
        tx, ty, tz, tw = struct.unpack_from(">4f", data, bo + 48)
        if abs(tw - 1.0) > 0.05:
            return ()
        raw_name = data[bo + 128 : bo + 176].split(b"\x00", 1)[0]
        name = raw_name.decode("ascii", errors="replace").strip()
        out.append(MsbBone(index=b, name=name, joint_pos=(tx, ty, tz)))
    return tuple(out)


def parse_msb_mesh(data: bytes) -> MsbMesh:
    """Parse an ``FSG*`` ``.msb`` 3D model buffer into geometry, skinning, and material metadata."""
    chunks = _read_fsg_chunks(data)
    textures = _parse_string_list(chunks.get(3, b""))
    shaders = _parse_string_list(chunks.get(4, b""))
    submeshes = _find_submeshes(data)

    idx_start, fallback_stride = _find_index_buffer_start(data, 0x400, submeshes)
    bones = _parse_embedded_bones(data, submeshes, idx_start)
    last = submeshes[-1]
    total_indices = last.first_index + last.tri_count * 3
    vb_start = idx_start + total_indices * 2

    positions: list[tuple[float, float, float]] = []
    uvs: list[tuple[float, float]] = []
    normals: list[tuple[float, float, float]] = []
    bone_indices: list[tuple[int, int, int, int]] = []
    bone_weights: list[tuple[float, float, float, float]] = []
    tangents: list[tuple[float, float, float]] = []
    weighted: list[bool] = []
    tris_by_sm: list[tuple[tuple[int, int, int], ...]] = []
    main_stride = fallback_stride

    for sm in submeshes:
        stride = _stride_for_submesh(sm.vertex_flags, fallback_stride)
        main_stride = stride
        uv_off, norm_off = _uv_and_normal_offsets(stride)
        is_skinned = bool(sm.vertex_flags & 0x10000000) and bool(sm.vertex_flags & _HAS_WEIGHTS) and stride >= 56
        if sm.vertex_flags & 0x10000000 and not sm.vertex_flags & _HAS_WEIGHTS and (sm.vertex_flags >> 20) & 0xF:
            norm_off, uv_off = 12, 24       # sin pesos: la normal va justo tras la posicion
        sm_vbase_off = vb_start + sm.first_vertex * stride
        v_base = len(positions)
        actual_verts = 0

        for vi in range(sm.vert_count):
            voff = sm_vbase_off + vi * stride
            if voff + stride > len(data):
                break
            x, y, z = struct.unpack_from(">3f", data, voff)
            u, v = struct.unpack_from(">2f", data, voff + uv_off)
            positions.append((x, y, z))
            uvs.append((u, 1.0 - v))
            if norm_off is not None and voff + norm_off + 12 <= len(data):
                nx, ny, nz = struct.unpack_from(">3f", data, voff + norm_off)
                normals.append((nx, ny, nz))
            else:
                normals.append((0.0, 1.0, 0.0))
            if is_skinned:
                w0, w1, w2, w3 = struct.unpack_from(">4e", data, voff + 12)
                b3, b2, b1, b0 = data[voff + 20 : voff + 24]
                tx, ty, tz = struct.unpack_from(">3f", data, voff + stride - 12)
                bone_indices.append((b0, b1, b2, b3))
                bone_weights.append((float(w0), float(w1), float(w2), float(w3)))
                tangents.append((tx, ty, tz))
            else:
                bone_indices.append((0, 0, 0, 0))
                bone_weights.append((1.0, 0.0, 0.0, 0.0))
                if sm.vertex_flags & 0x10000000 and voff + stride <= len(data):
                    tangents.append(struct.unpack_from(">3f", data, voff + stride - 12))
                else:
                    tangents.append((1.0, 0.0, 0.0))
            weighted.append(is_skinned)
            actual_verts += 1

        sm_tris: list[tuple[int, int, int]] = []
        ioff = idx_start + sm.first_index * 2
        for t in range(sm.tri_count):
            if ioff + t * 6 + 6 > len(data):
                break
            a, b, c = struct.unpack_from(">3H", data, ioff + t * 6)
            if a < actual_verts and b < actual_verts and c < actual_verts:
                sm_tris.append((v_base + a, v_base + b, v_base + c))
        tris_by_sm.append(tuple(sm_tris))

    return MsbMesh(
        textures=textures,
        shaders=shaders,
        submeshes=submeshes,
        positions=tuple(positions),
        uvs=tuple(uvs),
        normals=tuple(normals),
        triangles_by_submesh=tuple(tris_by_sm),
        vertex_stride=main_stride,
        bones=bones,
        bone_indices=tuple(bone_indices),
        bone_weights=tuple(bone_weights),
        tangents=tuple(tangents),
        weighted=tuple(weighted),
        material_textures=_material_textures(data),
    )


def export_msb_to_obj(
    data: bytes,
    obj_path: Path,
    *,
    texture_map: dict[str, Path] | None = None,
    scale: float = 0.01,
    submesh_indices: set[int] | None = None,
    center_xz: bool = False,
) -> Path:
    """Export an ``FSG*`` ``.msb`` mesh to Wavefront ``.obj`` + ``.mtl``."""
    mesh = parse_msb_mesh(data)
    obj_path.parent.mkdir(parents=True, exist_ok=True)
    mtl_path = obj_path.with_suffix(".mtl")

    selected_sms = [
        (sm, tris)
        for sm, tris in zip(mesh.submeshes, mesh.triangles_by_submesh)
        if submesh_indices is None or sm.index in submesh_indices
    ]
    if not selected_sms:
        raise ValueError("No matching submeshes to export")

    cx, cz = 0.0, 0.0
    if center_xz:
        used_verts = {vi for _, tris in selected_sms for a, b, c in tris for vi in (a, b, c)}
        if used_verts:
            xs = [mesh.positions[i][0] for i in used_verts]
            zs = [mesh.positions[i][2] for i in used_verts]
            cx = (min(xs) + max(xs)) * 0.5
            cz = (min(zs) + max(zs)) * 0.5

    tex_lookup = {k.lower(): v for k, v in (texture_map or {}).items()}

    mtl_lines: list[str] = [f"# Generated by gh_suite from {obj_path.stem}.msb"]
    used_mats: dict[int, str] = {}
    for sm, _ in selected_sms:
        m_idx = sm.material_index
        if m_idx in used_mats:
            continue
        mat_name = f"mat_{m_idx}"
        used_mats[m_idx] = mat_name
        mtl_lines.append(f"newmtl {mat_name}")
        mtl_lines.append("Kd 1.000 1.000 1.000")
        if m_idx < len(mesh.textures):
            tex_stem = Path(mesh.textures[m_idx]).stem.lower()
            if tex_stem in tex_lookup:
                mtl_lines.append(f"map_Kd {tex_lookup[tex_stem].name}")
    mtl_path.write_text("\n".join(mtl_lines) + "\n", encoding="utf-8")

    obj_lines: list[str] = [
        f"# Generated by gh_suite ({len(mesh.positions)} verts, {len(selected_sms)} submeshes, stride={mesh.vertex_stride})",
        f"mtllib {mtl_path.name}",
    ]
    for x, y, z in mesh.positions:
        obj_lines.append(f"v {(x - cx) * scale:.6f} {y * scale:.6f} {(z - cz) * scale:.6f}")
    for u, v in mesh.uvs:
        obj_lines.append(f"vt {u:.6f} {v:.6f}")
    has_normals = bool(mesh.normals)
    for nx, ny, nz in mesh.normals:
        obj_lines.append(f"vn {nx:.6f} {ny:.6f} {nz:.6f}")

    for sm, tris in selected_sms:
        obj_lines.append(f"g submesh_{sm.index}")
        obj_lines.append(f"usemtl {used_mats.get(sm.material_index, 'mat_0')}")
        for a, b, c in tris:
            i0, i1, i2 = a + 1, b + 1, c + 1
            if has_normals:
                obj_lines.append(f"f {i0}/{i0}/{i0} {i1}/{i1}/{i1} {i2}/{i2}/{i2}")
            else:
                obj_lines.append(f"f {i0}/{i0} {i1}/{i1} {i2}/{i2}")

    obj_path.write_text("\n".join(obj_lines) + "\n", encoding="utf-8")
    return obj_path
