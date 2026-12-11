"""Pruebas de ida y vuelta CAFEBAB4 (byte a byte contra WoR nativo) y conversion .msb -> .skin.xen."""
from __future__ import annotations

import pathlib
import struct

import pytest

from gh_suite.containers.neversoft import cas_archive
from gh_suite.formats.graphics import gh_scene
from gh_suite.formats.graphics import wor_model as W
from gh_suite.tools import skin_diff

ROOT = pathlib.Path(__file__).resolve().parents[3]
CAS_PAK = ROOT / "re-wor" / "assets" / "data" / "pak" / "archive" / "cas_pieces.pak.xen"
CAS_PAB = ROOT / "re-wor" / "assets" / "data" / "pak" / "archive" / "cas_pieces.pab.xen"


@pytest.mark.skipif(not CAS_PAK.is_file(), reason="No estan los assets de WoR")
def test_cafebab4_roundtrip_exact_bytes():
    """Decodifica los bloques CAFEBAB4 de la skin nativa 0xda63ecc5 de WoR y verifica bytes identicos al recodificar."""
    rows, _ = cas_archive.read_index(CAS_PAK.read_bytes())
    row = next(r for r in rows if r.key == 0xDA63ECC5)
    d = cas_archive.read_piece(CAS_PAB, row)
    L = gh_scene.layout(d)

    checked = 0
    for i in range(min(5, L.mesh_count)):
        sm = L.scene + L.off_mesh + i * gh_scene.WOR_SMESH
        _, co = struct.unpack_from(">II", d, sm + 0x64)
        if co in (0, 0xFFFFFFFF):
            continue
        p = L.scene + co
        counts, batches = W.decode_cafe_block(d, p)
        reencoded = W.encode_cafe_block(counts, batches)
        assert d[p : p + len(reencoded)] == reencoded
        checked += 1
    assert checked >= 3


@pytest.mark.skipif(not CAS_PAK.is_file(), reason="No estan los assets de WoR")
def test_build_rigged_skin_zero_anomalies(tmp_path):
    """Genera una .skin con pesos de 1, 2 y 3 huesos y comprueba 0 anomalias contra cas_pieces de WoR."""
    m = W.Mesh(
        pos=[(0.0, 1.70, 0.05), (0.18, 1.45, 0.02), (0.40, 1.23, -0.02), (0.0, 1.30, 0.04)],
        normal=[(0.0, 0.0, 1.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0)],
        color=[(1.0, 1.0, 1.0, 1.0)] * 4,
        uv=[(0.1, 0.2), (0.5, 0.2), (0.8, 0.7), (0.2, 0.8)],
        tris=[(0, 1, 3), (1, 2, 3)],
        tangent=[(1.0, 0.0, 0.0)] * 4,
        bones=[(6,), (4, 8), (8, 9, 10), (4,)],
        weights=[(1.0,), (0.4, 0.6), (0.2, 0.5, 0.3), (1.0,)],
    )
    raw = W.build_rigged_skin(m, "test_rigged", 0x11111111, 0x22222222, 0x33333333)
    skin_p = tmp_path / "test_rigged.skin.xen"
    skin_p.write_bytes(raw)

    ref = skin_diff.build_wor_reference(CAS_PAK, CAS_PAB)
    res = skin_diff.inspect_skin(skin_p, ref)
    assert res["anomalies"] == []
    assert res["cafe_meshes"] == 1
    assert res["max_bone"] == 10
