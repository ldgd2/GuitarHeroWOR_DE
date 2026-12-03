"""Pruebas de wor_model.py (modelos nuevos de WoR). Necesitan re-wor/assets (la plantilla del juego).
  python -m unittest discover -s tools/wtde2wor/tests -v
"""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import gh_scene as g  # noqa: E402
import wor_model as W  # noqa: E402
from gh_tex import is_pc_tex  # noqa: E402
from wt_chart import qbkey  # noqa: E402


def quad(n_side: int) -> W.Mesh:
    """Rejilla n x n en el suelo (y = 0), normal arriba."""
    m = W.Mesh()
    for j in range(n_side + 1):
        for i in range(n_side + 1):
            m.pos.append((i / n_side - 0.5, 0.0, j / n_side - 0.5))
            m.normal.append((0.0, 1.0, 0.0))
            m.color.append((1.0, 0.5, 0.25, 1.0))
            m.uv.append((i / n_side, j / n_side))
    w = n_side + 1
    for j in range(n_side):
        for i in range(n_side):
            a = j * w + i
            m.tris += [(a, a + w, a + 1), (a + 1, a + w, a + w + 1)]
    return m


@unittest.skipUnless(W.TEMPLATE_PAK.exists(), "falta re-wor/assets (plantilla del juego)")
class WorModel(unittest.TestCase):
    def test_rebuild_template_cube(self):
        """La plantilla reconstruida con su propia malla da la misma geometria, cajas y esferas."""
        T = W.template()
        cube = W.read_mdl(T)
        self.assertEqual((len(cube.pos), len(cube.tris)), (24, 12))
        tex_key = struct.unpack_from(">I", T, W.MAT + 0xE0)[0]
        out = W.build_mdl(cube, "cubo", tex_key, diffuse=(1, 1, 1, 1))
        self.assertEqual(out[W.VDATA:W.VDATA + 24 * 24], T[W.VDATA:W.VDATA + 24 * 24])   # vertices
        self.assertEqual(out[W.T_IHEAD:W.T_IHEAD + 32 + 72], T[W.T_IHEAD:W.T_IHEAD + 32 + 72])  # indices
        for o in (W.S, W.S + 0x20, W.SECTOR + 0x40, W.CGEOM + 0x10, W.SMESH):
            self.assertEqual(out[o:o + 16], T[o:o + 16], hex(o))
        self.assertEqual(out[W.MAT + 0xD0:W.MAT + 0xE0], T[W.MAT + 0xD0:W.MAT + 0xE0])   # color difuso (2,2,2,1)
        self.assertEqual(out[W.SMESH + 0x10:W.SMESH + 0x14], T[W.SMESH + 0x10:W.SMESH + 0x14])

    def test_new_mesh_layout(self):
        m = quad(20)
        d = W.build_mdl(m, "suelo", qbkey("suelo_tex"))
        L = g.layout(d)                                   # el lector general de escenas la entiende
        self.assertEqual((g.detect(d), L.mesh_count, L.sector_count, L.mat_count), ("wor", 1, 1, 1))
        chk, tpl, _ = g.materials(d, L)[0]
        self.assertEqual(tpl, 0x295D9C09)
        self.assertEqual(struct.unpack_from(">I", d, W.SMESH + 0x50)[0], chk)    # la malla usa su material
        self.assertEqual(struct.unpack_from(">I", d, W.MAT + 0xE0)[0], qbkey("suelo_tex"))
        self.assertEqual(struct.unpack_from(">I", d, W.S + 0x78)[0], 0xFFFFFFFF)  # sin QTRE
        footer = struct.unpack_from(">I", d, W.S + 0x3C)[0] + 32
        ioff = struct.unpack_from(">I", d, W.SMESH + 0x30)[0] + W.S
        self.assertEqual(ioff % 128, 0)
        self.assertLessEqual(ioff + 32 + 6 * len(m.tris), footer)
        self.assertEqual(d[footer:], W.template()[W.T_DATA_END:])              # cola de la plantilla
        back = W.read_mdl(d)
        self.assertEqual(back.tris, m.tris)
        for a, b in zip(back.pos, m.pos):
            self.assertEqual(a, tuple(struct.unpack(">3f", struct.pack(">3f", *b))))
        for a, b in zip(back.uv, m.uv):
            self.assertAlmostEqual(a[0], b[0], places=2)
            self.assertAlmostEqual(a[1], b[1], places=2)
        self.assertAlmostEqual(back.normal[0][1], 1.0, places=2)
        self.assertAlmostEqual(back.color[0][1], 0.5, places=1)
        lo = struct.unpack_from(">3f", d, W.S)
        hi = struct.unpack_from(">3f", d, W.S + 16)
        self.assertEqual((lo, hi), ((-0.5, 0.0, -0.5), (0.5, 0.0, 0.5)))
        r = struct.unpack_from(">f", d, W.SMESH + 12)[0]
        self.assertAlmostEqual(r, 0.5 ** 0.5, places=4)

    def test_split_and_limits(self):
        m = quad(300)                                     # 90601 vertices: no cabe en una malla
        with self.assertRaises(ValueError):
            W.build_mdl(m, "x", 0)
        parts = W.split_mesh(m)
        self.assertGreater(len(parts), 1)
        self.assertEqual(sum(len(p.tris) for p in parts), len(m.tris))
        for p in parts:
            self.assertLessEqual(len(p.pos), W.MAX_VERTS)
            W.build_mdl(p, "x", 0)
        with self.assertRaises(ValueError):
            W.build_mdl(W.Mesh(), "vacia", 0)

    def test_texture(self):
        import io
        from PIL import Image
        b = io.BytesIO()
        Image.new("RGB", (64, 32), (200, 30, 10)).save(b, "PNG")
        pc = W.pc_tex([(qbkey("a_tex"), b.getvalue()), (qbkey("b_tex"), W.white_png())])
        self.assertTrue(is_pc_tex(pc))
        x = W.build_tex([(qbkey("a_tex"), b.getvalue())])
        cnt, tbl = struct.unpack_from(">HI", x, 6)
        e = x[tbl:tbl + 40]
        self.assertEqual((cnt, e[2], struct.unpack_from(">I", e, 4)[0]), (1, 0x02, qbkey("a_tex")))
        self.assertEqual(struct.unpack_from(">HH", e, 8), (64, 32))


if __name__ == "__main__":
    unittest.main()
