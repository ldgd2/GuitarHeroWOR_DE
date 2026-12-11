"""Comparador estructural de archivos .skin.xen contra el conjunto valido de Warriors of Rock.

Construye una huella de referencia a partir de todas las .skin nativas de cas_pieces de WoR
y detecta cualquier anomalia en materiales (plantilla, vs_cnt, ps_cnt, tex_cnt, tamano),
cabecera CScene, sMesh (flags, strides, punteros, +0x84/+0x85) y bloques CAFEBAB4.
"""
from __future__ import annotations

import argparse
import json
import struct
from collections import defaultdict
from pathlib import Path

from gh_suite.containers.neversoft import cas_archive
from gh_suite.formats.charts.wt_chart import qbkey
from gh_suite.formats.graphics import gh_scene, gh_tex


def parse_material_detail(d: bytes, o: int) -> dict:
    chk = struct.unpack_from(">I", d, o)[0]
    tpl = struct.unpack_from(">I", d, o + 0x70)[0]
    vs_cnt, vs_off, ps_cnt, ps_off, tex_cnt, tex_off = struct.unpack_from(">6I", d, o + 0x78)
    size = struct.unpack_from(">I", d, o + 0x94)[0]
    tkeys = ()
    if 0 < tex_cnt <= 16 and tex_off + 4 * tex_cnt <= size:
        tkeys = struct.unpack_from(f">{tex_cnt}I", d, o + tex_off)
    return {
        "checksum": chk,
        "template": tpl,
        "vs_cnt": vs_cnt,
        "vs_off": vs_off,
        "ps_cnt": ps_cnt,
        "ps_off": ps_off,
        "tex_cnt": tex_cnt,
        "tex_off": tex_off,
        "size": size,
        "tex_keys": tkeys,
    }


def build_wor_reference(cas_pak: Path, cas_pab: Path) -> dict:
    rows, _ = cas_archive.read_index(cas_pak.read_bytes())
    skin_type = qbkey(".skin")
    shader_sigs: dict[int, set[tuple[int, int, int, int]]] = defaultdict(set)
    smesh_flags: set[int] = set()
    smesh_strides: set[tuple[int, int]] = set()
    smesh_unk84: set[tuple[int, int]] = set()
    max_bone_seen = 0

    for r in rows:
        if r.type != skin_type:
            continue
        try:
            d = cas_archive.read_piece(cas_pab, r)
            if gh_scene.detect(d) != "wor":
                continue
            L = gh_scene.layout(d)
        except Exception:
            continue

        mo = L.mat_start + 16
        for _ in range(L.mat_count):
            if mo + 0x98 > len(d):
                break
            m = parse_material_detail(d, mo)
            shader_sigs[m["template"]].add((m["vs_cnt"], m["ps_cnt"], m["tex_cnt"], m["size"]))
            mo += m["size"]
            if m["size"] == 0:
                break

        for i in range(L.mesh_count):
            sm = L.scene + L.off_mesh + i * gh_scene.WOR_SMESH
            if sm + gh_scene.WOR_SMESH > len(d):
                break
            _, st0, _, _ = struct.unpack_from(">IBBH", d, sm + 0x10)
            _, st1, _, _ = struct.unpack_from(">IBBH", d, sm + 0x18)
            fl = struct.unpack_from(">I", d, sm + 0x24)[0]
            smesh_flags.add(fl)
            smesh_strides.add((st0, st1))
            smesh_unk84.add((d[sm + 0x84], d[sm + 0x85]))
            _, co = struct.unpack_from(">II", d, sm + 0x64)
            if co not in (0, 0xFFFFFFFF):
                cur = L.scene + co + 32
                while cur + 16 <= len(d) and d[cur + 12 : cur + 16] == b"\xfa\xce\xf0\x00":
                    nv = struct.unpack_from(">I", d, cur)[0]
                    if nv == 0 or nv > 10000:
                        break
                    max_bone_seen = max(max_bone_seen, max(d[cur + 4 : cur + 8]))
                    cur += 16 + nv * 32

    return {
        "shader_sigs": {k: sorted(v) for k, v in shader_sigs.items()},
        "smesh_flags": sorted(smesh_flags),
        "smesh_strides": sorted(smesh_strides),
        "smesh_unk84": sorted(smesh_unk84),
        "max_bone_seen": max_bone_seen,
    }


def inspect_skin(skin_path: Path, ref: dict, tex_path: Path | None = None) -> dict:
    d = skin_path.read_bytes()
    anomalies: list[str] = []
    kind = gh_scene.detect(d)
    if kind != "wor":
        return {"path": str(skin_path), "format": kind, "anomalies": [f"formato={kind} (esperado wor)"]}

    try:
        L = gh_scene.layout(d)
    except Exception as exc:
        return {"path": str(skin_path), "format": kind, "anomalies": [f"layout error: {exc}"]}

    if L.dq not in (0, 0xFFFFFFFF) and L.dq + 32 > len(d):
        anomalies.append(f"dq fuera de rango: 0x{L.dq:x} > len 0x{len(d):x}")

    footer = 128 + struct.unpack_from(">I", d, L.scene + 0x3C)[0]
    if footer > len(d):
        anomalies.append(f"CScene+0x3C fuera de rango: {footer} > {len(d)}")

    tex_keys_have: set[int] = set()
    if tex_path and tex_path.is_file():
        td = tex_path.read_bytes()
        if len(td) >= 28 and struct.unpack_from(">I", td, 0)[0] == gh_tex.MAGIC:
            tcnt, tbl = struct.unpack_from(">HI", td, 6)
            for i in range(tcnt):
                eo = tbl + i * gh_tex.ENTRY
                if eo + gh_tex.ENTRY <= len(td):
                    k = struct.unpack_from(">I", td, eo + 4)[0]
                    sz = struct.unpack_from(">I", td, eo + 32)[0]
                    tex_keys_have.add(k)
                    if sz == 0:
                        anomalies.append(f"tex[{i}] 0x{k:08x} tiene sz=0")

    shader_sigs = ref["shader_sigs"]
    flags_set = set(ref["smesh_flags"])
    strides_set = {tuple(x) for x in ref["smesh_strides"]}

    mo = L.mat_start + 16
    for mi in range(L.mat_count):
        if mo + 0x98 > len(d):
            anomalies.append(f"mat[{mi}] truncado en 0x{mo:x}")
            break
        m = parse_material_detail(d, mo)
        tpl = m["template"]
        sig = (m["vs_cnt"], m["ps_cnt"], m["tex_cnt"], m["size"])
        if tpl not in shader_sigs:
            anomalies.append(f"mat[{mi}] shader desconocido en WoR: 0x{tpl:08x} sig={sig}")
        elif list(sig) not in [list(s) for s in shader_sigs[tpl]]:
            anomalies.append(
                f"mat[{mi}] shader 0x{tpl:08x} layout distinto a WoR: tiene {sig}, WoR espera {shader_sigs[tpl]}"
            )
        mo += m["size"]
        if m["size"] == 0:
            anomalies.append(f"mat[{mi}] size=0")
            break

    cafe_meshes = 0
    max_bone = 0
    for i in range(L.mesh_count):
        sm = L.scene + L.off_mesh + i * gh_scene.WOR_SMESH
        if sm + gh_scene.WOR_SMESH > len(d):
            anomalies.append(f"sMesh[{i}] truncado")
            break
        voff0, st0, _, nv0 = struct.unpack_from(">IBBH", d, sm + 0x10)
        voff1, st1, _, nv1 = struct.unpack_from(">IBBH", d, sm + 0x18)
        if struct.unpack_from(">I", d, sm + 0x14)[0] == 0xFFFFFFFF:
            anomalies.append(f"sMesh[{i}] +0x14 == 0xFFFFFFFF (sMesh GH5 sin convertir)")
        fl = struct.unpack_from(">I", d, sm + 0x24)[0]
        if fl not in flags_set:
            anomalies.append(f"sMesh[{i}] flags nunca vistos en WoR: 0x{fl:08x}")
        if (st0, st1) not in strides_set:
            anomalies.append(f"sMesh[{i}] strides nunca vistos en WoR: {(st0, st1)}")
        ioff = struct.unpack_from(">I", d, sm + 0x30)[0]
        ibytes = struct.unpack_from(">I", d, sm + 0x3C)[0]
        if L.scene + ioff + 32 + ibytes > len(d):
            anomalies.append(f"sMesh[{i}] indices fuera de archivo")
        bc, co = struct.unpack_from(">II", d, sm + 0x64)
        if co not in (0, 0xFFFFFFFF):
            cafe_meshes += 1
            p = L.scene + co
            if p + 32 > len(d) or d[p : p + 4] != b"\xca\xfe\xba\xb4":
                anomalies.append(f"sMesh[{i}] cafe_off=0x{co:x} no apunta a CAFEBAB4")
            else:
                cur = p + 32
                verts_cafe = 0
                while cur + 16 <= len(d) and d[cur + 12 : cur + 16] == b"\xfa\xce\xf0\x00":
                    nv = struct.unpack_from(">I", d, cur)[0]
                    nv2 = struct.unpack_from(">I", d, cur + 8)[0]
                    if nv != nv2 or nv == 0 or nv > 10000:
                        anomalies.append(f"sMesh[{i}] lote CAFEBAB4 corrupto nv={nv}/{nv2}")
                        break
                    max_bone = max(max_bone, max(d[cur + 4 : cur + 8]))
                    verts_cafe += nv
                    cur += 16 + nv * 32
                _, verts_decl = struct.unpack_from(">HH", d, sm + 0x7A)
                if verts_cafe != verts_decl:
                    anomalies.append(f"sMesh[{i}] CAFEBAB4 verts={verts_cafe} != sMesh verts={verts_decl}")

    return {
        "path": str(skin_path),
        "mesh_count": L.mesh_count,
        "mat_count": L.mat_count,
        "cafe_meshes": cafe_meshes,
        "max_bone": max_bone,
        "anomalies": anomalies,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--assets", type=Path, default=Path("re-wor/assets"))
    ap.add_argument("--chars", type=Path, default=Path("re-wor/mods/characters"))
    ap.add_argument("--filter", type=str, default="")
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args(argv)

    arch = args.assets / "data" / "pak" / "archive"
    ref = build_wor_reference(arch / "cas_pieces.pak.xen", arch / "cas_pieces.pab.xen")

    results = []
    for char_dir in sorted(args.chars.iterdir()):
        if not char_dir.is_dir():
            continue
        if args.filter and args.filter.lower() not in char_dir.name.lower():
            continue
        for sp in sorted(char_dir.rglob("*.skin.xen")):
            tp = sp.with_name(sp.name[: -len(".skin.xen")] + ".tex.xen")
            info = inspect_skin(sp, ref, tp)
            info["character"] = char_dir.name
            results.append(info)

    bad = [r for r in results if r["anomalies"]]
    print(f"Revisados {len(results)} archivos .skin.xen; con anomalias: {len(bad)}")
    for r in bad:
        print(f"\n[{r['character']}] {Path(r['path']).name} (meshes={r.get('mesh_count')}, cafe={r.get('cafe_meshes')}, max_bone={r.get('max_bone')})")
        for a in r["anomalies"][:10]:
            print(f"  - {a}")
        if len(r["anomalies"]) > 10:
            print(f"  ... y {len(r['anomalies']) - 10} mas")

    if args.json:
        args.json.write_text(json.dumps({"ref_shaders": len(ref["shader_sigs"]), "results": results}, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
