"""Exporta las escenas (.scn/.mdl/.skin) de un pak de zona a OBJ + MTL para inspeccionarlas en Blender.

    python tools/wtde2wor/scene_to_obj.py <zona.pak.xen> [carpeta_salida] [--sin-blend]

Acepta paks ya convertidos (formato WoR) y paks originales de GHWT (convierte cada escena al vuelo).
Cada malla es un objeto llamado <sector>__m<indice>__<plantilla>_b<blend>[_bb]:
  blend 0 opaco, 1 mezcla alfa, 3 aditivo; _bb = billboard (siempre mira a la camara en el juego).
El MTL da un color por plantilla; las mallas con blend 1/3 salen semitransparentes.
Sin texturas (las de X360 van en mosaico). Al final lista las mallas mas grandes y, si encuentra Blender
(variable BLENDER o Program Files), guarda tambien un .blend listo para abrir.
"""
from __future__ import annotations

import colorsys
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gh_scene as g  # noqa: E402
import venue_lights  # noqa: E402
import wor_pak  # noqa: E402

U = lambda d, o: struct.unpack_from(">I", d, o)[0]  # noqa: E731
SCENE_TYPES = {(~zlib.crc32(s.encode())) & 0xFFFFFFFF for s in (".scn", ".mdl", ".skin")}


def _half(h: int) -> float:
    return struct.unpack("<e", struct.pack("<H", h))[0]


def _unpack_normal(n: int) -> tuple[float, float, float]:
    def s(v, bits, scale):
        if v & (1 << (bits - 1)):
            v -= 1 << bits
        return v / scale
    return s(n & 0x7FF, 11, 1023.0), s((n >> 11) & 0x7FF, 11, 1023.0), s((n >> 22) & 0x3FF, 10, 511.0)


def _layout(flags: int, stride: int):
    """(compressed, offset normal, offset uv0) que encaja con el stride real; None si ninguno encaja."""
    for comp in (True, False):
        parts = g._vertex_parts(flags, comp)
        if sum(n for _, n in parts) != stride:
            continue
        o = 0
        on = ouv = None
        for kind, n in parts:
            if kind == "normal" and on is None:
                on = o
            if kind == "uv" and ouv is None:
                ouv = o
            o += n
        return comp, on, ouv
    return None


def export(pak: Path, out_dir: Path) -> None:
    names = venue_lights.load_known_names(Path(__file__).resolve().parents[2])
    nm = lambda k: names.get(k, f"{k:08x}")  # noqa: E731
    raw = pak.read_bytes()
    raw = wor_pak.dechnk(raw) if raw[:4] == b"CHNK" else raw
    ents, _, _ = wor_pak.read_pak(raw)
    out_dir.mkdir(parents=True, exist_ok=True)
    obj = out_dir / (pak.name.split(".")[0] + ".obj")
    mtl = obj.with_suffix(".mtl")
    lines = [f"mtllib {mtl.name}"]
    mats: dict[str, tuple[int, int]] = {}
    sizes = []
    vbase = 1
    for e in ents:
        if e.type not in SCENE_TYPES:
            continue
        kind = g.detect(e.data)
        if kind == "wt":
            d = g.wt_to_wor(e.data)
        elif kind == "wor":
            d = e.data
        else:
            continue
        L = g.layout(d)
        S = L.scene
        mat_info = {}
        o = L.mat_start + 16
        for ch, tpl, sz in g.materials(d, L):
            mat_info[ch] = (tpl, U(d, o + 0xA8))
            o += sz
        try:
            sector_of = {m: nm(n) for n, ms in g.sector_meshes(d).items() for m in ms}
        except Exception:
            sector_of = {}
        scene_name = Path(nm(e.fullname).replace("\\", "/")).name.split(".")[0]
        for i in range(L.mesh_count):
            mo = S + L.off_mesh + i * g.WOR_SMESH
            off, stride, _, cnt = struct.unpack_from(">IBBH", d, mo + 0x10)
            flags = U(d, mo + 0x24)
            ioff, isize = U(d, mo + 0x30), U(d, mo + 0x3C)
            nidx = struct.unpack_from(">H", d, mo + 0x7A)[0]
            if not off or not cnt or not ioff or not nidx:
                continue        # mallas con pesos (flujo en 0x18) o vacias
            lay = _layout(flags, stride)
            if lay is None:
                continue
            comp, on, ouv = lay
            vb = S + off + 32
            ib = S + ioff + 32
            if ib + nidx * 2 > len(d) or vb + cnt * stride > len(d):
                continue
            tpl, blend = mat_info.get(U(d, mo + 0x50), (0, 0))
            mname = f"t{tpl:08x}_b{blend}"
            mats[mname] = (tpl, blend)
            bb = "_bb" if flags & (1 << 12) else ""
            oname = f"{sector_of.get(i, scene_name)}__m{i}__{mname}{bb}"
            lines.append(f"o {oname}")
            lines.append(f"usemtl {mname}")
            lo = [1e30] * 3
            hi = [-1e30] * 3
            for v in range(cnt):
                p = vb + v * stride
                x, y, z = struct.unpack_from(">3f", d, p)
                for a, val in enumerate((x, y, z)):
                    lo[a] = min(lo[a], val)
                    hi[a] = max(hi[a], val)
                lines.append(f"v {x:.4f} {y:.4f} {z:.4f}")
            for v in range(cnt):
                p = vb + v * stride
                if ouv is None:
                    lines.append("vt 0 0")
                elif comp:
                    u_, v_ = struct.unpack_from(">2H", d, p + ouv)
                    lines.append(f"vt {_half(u_):.4f} {1 - _half(v_):.4f}")
                else:
                    u_, v_ = struct.unpack_from(">2f", d, p + ouv)
                    lines.append(f"vt {u_:.4f} {1 - v_:.4f}")
            for v in range(cnt):
                p = vb + v * stride
                if on is None:
                    lines.append("vn 0 1 0")
                elif comp:
                    lines.append("vn %.3f %.3f %.3f" % _unpack_normal(U(d, p + on)))
                else:
                    lines.append("vn %.3f %.3f %.3f" % struct.unpack_from(">3f", d, p + on))
            idx = struct.unpack_from(f">{nidx}H", d, ib)
            for t in range(0, nidx - 2, 3):
                a, b, c = idx[t:t + 3]
                if a == b or b == c or a == c or max(a, b, c) >= cnt:
                    continue
                a, b, c = a + vbase, b + vbase, c + vbase
                lines.append(f"f {a}/{a}/{a} {b}/{b}/{b} {c}/{c}/{c}")
            vbase += cnt
            diag = sum((h - l) ** 2 for l, h in zip(lo, hi)) ** 0.5
            sizes.append((diag, oname, cnt))
    obj.write_text("\n".join(lines) + "\n", encoding="utf-8")
    ml = []
    for mname, (tpl, blend) in sorted(mats.items()):
        r, gg, b = colorsys.hsv_to_rgb((tpl % 360) / 360.0, 0.55, 0.9)
        ml += [f"newmtl {mname}", f"Kd {r:.3f} {gg:.3f} {b:.3f}", f"d {1.0 if blend == 0 else 0.4}", "illum 1", ""]
    mtl.write_text("\n".join(ml), encoding="utf-8")
    print(f"{obj}  ({len(sizes)} mallas)")
    print("Mallas mas grandes (diagonal en metros, vertices):")
    for diag, oname, cnt in sorted(sizes, reverse=True)[:25]:
        print(f"  {diag:8.1f}  {cnt:6d}  {oname}")


_BLEND_SCRIPT = """
import bpy, sys
src, dst = sys.argv[sys.argv.index('--') + 1:][:2]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.obj_import(filepath=src, forward_axis='NEGATIVE_Z', up_axis='Y')
bpy.ops.wm.save_as_mainfile(filepath=dst)
print('BLEND_OK', len(bpy.data.objects))
"""


def find_blender() -> Path | None:
    """BLENDER del entorno, o la instalacion mas nueva en Program Files."""
    import os
    env = os.environ.get("BLENDER")
    if env and Path(env).is_file():
        return Path(env)
    for root in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if root:
            found = sorted(Path(root, "Blender Foundation").glob("Blender*/blender.exe"))
            if found:
                return found[-1]
    return None


def to_blend(obj: Path) -> Path | None:
    """Importa el OBJ en Blender (sin ventana) y guarda un .blend al lado."""
    import subprocess
    import tempfile
    exe = find_blender()
    if exe is None:
        print("Blender no encontrado (define BLENDER=ruta\\blender.exe); importa el .obj a mano.")
        return None
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(_BLEND_SCRIPT)
    blend = obj.with_suffix(".blend")
    r = subprocess.run([str(exe), "-b", "--factory-startup", "--python", f.name, "--", str(obj), str(blend)],
                       capture_output=True, text=True)
    Path(f.name).unlink(missing_ok=True)
    if "BLEND_OK" not in r.stdout:
        print("Blender fallo:", (r.stdout + r.stderr)[-800:])
        return None
    print(blend)
    return blend


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    args = [a for a in sys.argv[1:] if a != "--sin-blend"]   # --sin-blend: solo el OBJ (el addon WoR Bridge)
    src = Path(args[0])
    out = Path(args[1]) if len(args) > 1 else src.parent / "obj_export"
    export(src, out)
    if "--sin-blend" not in sys.argv:
        to_blend(out / (src.name.split(".")[0] + ".obj"))
