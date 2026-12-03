"""Pruebas de la conversion de objetos 3D de DE Studio a modelos de WoR (DEStudio/editor/song/studio_models.py).

Simulan lo que manda el editor al compilar (arrays en base64, como realmodels.js) sobre una copia temporal de un
mod de cancion; si no hay ninguno, se saltan.
  python -m unittest discover -s tools/wtde2wor/tests -v
"""
from __future__ import annotations

import base64
import re
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(ROOT / "DEStudio"))

import song_extras as X  # noqa: E402
import wor_model as W  # noqa: E402
from wor_pak import read_pak  # noqa: E402
from wt_chart import qbkey  # noqa: E402
from editor.song import studio_models as M  # noqa: E402

BS = "\\"


def find_song_mod() -> Path | None:
    for name in ("last_christmas", "i_dont_love_you"):
        m = ROOT / "re-wor" / "mods" / name
        if list((m / "data" / "songs").glob("*_song.pak.xen")):
            return m
    return None


def b64(fmt: str, values) -> str:
    return base64.b64encode(struct.pack("<" + fmt * len(values), *values)).decode()


def quad_part(image: bool) -> dict:
    """Un cuadrado de 2 triangulos, como lo manda el editor."""
    pos = [-1, 0, 0, 1, 0, 0, 1, 2, 0, -1, 2, 0]
    png = base64.b64encode(W.white_png()).decode() if image else None
    return {"pos": b64("f", pos), "normal": b64("f", [0, 0, 1] * 4), "color": b64("f", [1, 1, 1, 1] * 4),
            "uv": b64("f", [0, 0, 1, 0, 1, 1, 0, 1]), "tris": b64("I", [0, 1, 2, 0, 2, 3]), "image": png,
            "diffuse": [1, 0.5, 0.2, 1]}


@unittest.skipUnless(find_song_mod(), "falta un mod de cancion")
class StudioModels(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        src = find_song_mod()
        self.song, pak = X.song_files(src)
        self.pak = self.tmp / pak.name
        shutil.copy2(pak, self.pak)
        X.apply_pak(self.pak, self.song, None, None, "s")   # el mod real puede tener ya modelos del editor
        self.orig = [e.fullname for e in read_pak(self.pak.read_bytes())[0]]
        self._cache = M.paths.CACHE
        M.paths.CACHE = self.tmp / "cache"

    def tearDown(self):
        M.paths.CACHE = self._cache
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_mesh_decoding(self):
        mesh = M.mesh_of(quad_part(False))
        self.assertEqual(len(mesh.pos), 4)
        self.assertEqual(mesh.tris, [(0, 1, 2), (0, 2, 3)])
        self.assertEqual(mesh.pos[2], (1.0, 2.0, 0.0))
        bad = quad_part(False)
        bad["tris"] = b64("I", [0, 1, 9])
        with self.assertRaises(ValueError):
            M.mesh_of(bad)

    @unittest.skipUnless(shutil.which("node") and (ROOT / "DEStudio" / "web" / "node_modules" / "three").exists(), "falta node o three")
    def test_parts_from_editor_code(self):
        # las partes las genera el codigo real del editor (meshparts.js, prueba de node) y se convierten a .mdl
        import json
        import subprocess
        out = self.tmp / "parts.json"
        r = subprocess.run(["node", str(ROOT / "DEStudio" / "web" / "tests" / "props3d.test.mjs"), str(out)],
                           capture_output=True, text=True, timeout=120)
        self.assertIn("PROPS3D_TEST OK", r.stdout, r.stdout + r.stderr)
        parts = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(len(parts), 2)
        for part in parts:
            mesh = M.mesh_of(part)
            back = W.read_mdl(W.build_mdl(mesh, "s_prueba", qbkey("s_prueba_tex"), tuple(part["diffuse"])))
            self.assertEqual(len(back.pos), len(mesh.pos))
            self.assertEqual(len(back.tris), 6)
            ys = [p[1] for p in back.pos]
            self.assertAlmostEqual(min(ys), 0, places=4)
            self.assertAlmostEqual(max(ys), 4, places=4)

    def test_models_into_pak_with_motion(self):
        job = [{"id": 3, "name": "Cartel", "t": 2000, "dur": 6000, "pos": [1, 0, -2], "quat": [0, 0, 0, 1],
                "keys": [[2, 1, 0, -2, 0, 0, 0, 1], [8, 4, 1, -2, 0, 0.7071, 0, 0.7071]],
                "parts": [quad_part(True), quad_part(False)]}]
        r = M.apply(self.pak, self.song, job)
        self.assertEqual((r["models"], r["objects"]), (2, 1))
        keys = {e.fullname for e in read_pak(self.pak.read_bytes())[0]}
        for i in range(2):
            self.assertIn(qbkey("models" + BS + X.extra_path(self.song, i, ".mdl", "s")), keys)
        lines = X.edfx_path(self.pak, self.song, "s").read_text(encoding="utf-8").splitlines()
        nat = [x for x in lines if x.startswith("native ")]
        self.assertEqual(len(nat), 2)
        self.assertTrue(nat[0].startswith("native model 2000 6000 1 0 -2 0 0 0 1 "), nat[0])
        self.assertTrue(nat[0].endswith(" song:" + X.extra_path(self.song, 0, ".mdl", "s")), nat[0])
        nk = [x for x in lines if x.startswith("nkey ")]
        self.assertEqual(len(nk), 4)                            # 2 claves por cada parte
        self.assertTrue(re.match(r"^nkey 8000 4 1 -2 0 0\.7071 0 0\.7071$", nk[1]), nk[1])
        # quitar: el pak vuelve a lo de antes y el .studio.edfx desaparece
        M.apply(self.pak, self.song, [])
        self.assertEqual([e.fullname for e in read_pak(self.pak.read_bytes())[0]], self.orig)
        self.assertFalse(X.edfx_path(self.pak, self.song, "s").exists())


if __name__ == "__main__":
    unittest.main()
