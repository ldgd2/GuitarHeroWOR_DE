"""Pruebas de song_extras.py (modelos y objetos extra en el pak de una cancion).

Usan una copia temporal de un mod de cancion y el global.pak del juego (re-wor/assets); si no estan, se saltan.
  python -m unittest discover -s tools/wtde2wor/tests -v
"""
from __future__ import annotations

import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import song_extras as X  # noqa: E402
from wor_pak import read_pak  # noqa: E402
from wt_chart import qbkey  # noqa: E402

ROOT = HERE.parents[2]
GLOBAL = ROOT / "re-wor" / "assets" / "data" / "zones" / "global.pak.xen"
MODEL = "GH_Rockers/Silhouette_M.skin"
BS = "\\"

# Mismo orden de campos que lee edfx.cpp: native <tipo> <t> <dur> x y z qx qy qz qw r g b v0 v1 v2 <recurso>
NATIVE_RE = re.compile(r"^native (model|pfx|light) (\d+) (\d+)((?: -?[0-9.]+){13}) (\S.*)$")


def find_song_mod() -> Path | None:
    for name in ("last_christmas", "i_dont_love_you"):
        m = ROOT / "re-wor" / "mods" / name
        if list((m / "data" / "songs").glob("*_song.pak.xen")):
            return m
    return None


SPEC = {"objects": [
    {"model": MODEL, "from": "global", "t": 10, "dur": 20, "pos": [-2, 0, 1], "yaw": 180},
    {"model": MODEL, "from": "global", "t": 40, "dur": 5, "pos": [2, 0, 1]},     # mismo modelo: una sola copia
    {"model": MODEL, "t": 15, "dur": 10, "pos": [0, 0, 3]},                       # el que ya tiene el juego
    {"pfx": "gp_fx_fireplume_01", "t": 12, "dur": 4, "pos": [3, 0, 0]},
    {"light": 2, "t": 12, "dur": 4, "pos": [0, 6, 0], "rgb": [1, 0.2, 0.1], "range": 10, "radius": 1.5},
]}


@unittest.skipUnless(GLOBAL.exists() and find_song_mod(), "faltan global.pak o un mod de cancion")
class SongExtras(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        src = find_song_mod()
        self.mod = self.tmp / src.name
        (self.mod / "data" / "songs").mkdir(parents=True)
        self.song, pak = X.song_files(src)
        shutil.copy2(pak, self.mod / "data" / "songs" / pak.name)
        self.pak = self.mod / "data" / "songs" / pak.name
        X.apply(self.mod, None)              # el mod real puede tener ya extras: se parte del pak limpio
        self.orig = self.pak.read_bytes()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def entries(self):
        return read_pak(self.pak.read_bytes())[0]

    def test_models_go_into_song_pak(self):
        r = X.apply(self.mod, SPEC, self.tmp / "respaldo")
        self.assertEqual((r["models"], r["objects"]), (1, 5))
        tex_src, mesh_src = X.take_model(GLOBAL.read_bytes(), MODEL)
        ents = self.entries()
        k_tex = qbkey("models" + BS + X.extra_path(self.song, 0, ".tex"))
        k_mesh = qbkey("models" + BS + X.extra_path(self.song, 0, ".skin"))
        tex = [e for e in ents if e.fullname == k_tex]
        mesh = [e for e in ents if e.fullname == k_mesh]
        self.assertEqual((len(tex), len(mesh)), (1, 1))
        tex, mesh = tex[0], mesh[0]
        self.assertEqual(tex.data, tex_src.data)
        self.assertEqual(mesh.data, mesh_src.data)
        self.assertEqual(mesh.parent, k_tex)                       # la malla apunta a sus texturas
        self.assertEqual(mesh.name, tex.name)
        self.assertEqual(mesh.ctx, qbkey(self.song))
        self.assertEqual(ents.index(mesh), ents.index(tex) + 1)
        # no puede llamarse como el modelo del juego (ya cargado desde global.pak)
        self.assertNotEqual(mesh.name, mesh_src.name)
        # alineado a 4096 como los modelos de los paks del juego
        self.assertEqual((tex.align, mesh.align), (4096, 4096))

    def test_rest_of_pak_unchanged(self):
        before = read_pak(self.orig)
        X.apply(self.mod, SPEC)
        after = read_pak(self.pak.read_bytes())
        own = X._extra_keys(self.song)
        kept = [(e.type, e.ctx, e.fullname, e.name, e.parent, e.flags, e.data) for e in after[0] if e.fullname not in own]
        self.assertEqual(kept, [(e.type, e.ctx, e.fullname, e.name, e.parent, e.flags, e.data) for e in before[0]])
        self.assertEqual((after[1].ctx, after[1].fullname), (before[1].ctx, before[1].fullname))   # fila .last

    def test_idempotent_and_removable(self):
        X.apply(self.mod, SPEC)
        once = self.pak.read_bytes()
        X.apply(self.mod, SPEC)
        self.assertEqual(self.pak.read_bytes(), once)
        X.apply(self.mod, None)
        self.assertEqual([e.fullname for e in self.entries()], [e.fullname for e in read_pak(self.orig)[0]])
        self.assertFalse((self.pak.with_name(f"{self.song}.extras.edfx")).exists())

    def test_edfx_lines(self):
        X.apply(self.mod, SPEC)
        lines = (self.pak.with_name(f"{self.song}.extras.edfx")).read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[:2], ["EDFX 1", f"song {self.song}"])
        nat = [NATIVE_RE.match(x) for x in lines[2:]]
        self.assertTrue(all(nat), lines)
        self.assertEqual([m.group(1) for m in nat], ["model", "model", "model", "pfx", "light"])
        self.assertEqual([(int(m.group(2)), int(m.group(3))) for m in nat],
                         [(10000, 20000), (40000, 5000), (15000, 10000), (12000, 4000), (12000, 4000)])
        song_asset = "song:" + X.extra_path(self.song, 0, ".skin")
        self.assertEqual([m.group(5) for m in nat][:3], [song_asset, song_asset, MODEL.replace("/", BS)])
        q = [float(v) for v in nat[0].group(4).split()][3:7]           # yaw 180 -> (0, 1, 0, 0)
        self.assertAlmostEqual(q[1], 1.0, places=3)
        self.assertAlmostEqual(q[3], 0.0, places=3)
        light = [float(v) for v in nat[4].group(4).split()]
        self.assertEqual(light[7:10], [1.0, 0.2, 0.1])
        self.assertEqual(light[10:], [10.0, 1.5, 2.0])

    def test_backup_once(self):
        X.apply(self.mod, SPEC, self.tmp / "respaldo")
        X.apply(self.mod, None, self.tmp / "respaldo")
        b = self.tmp / "respaldo" / self.song / self.pak.name
        self.assertEqual(b.read_bytes(), self.orig)

    def test_motion_keys(self):
        # claves de movimiento: "nkey <ms> x y z qx qy qz qw" justo detras de su native, en orden de tiempo
        spec = {"objects": [{"model": MODEL, "t": 1, "dur": 4, "pos": [0, 0, 0],
                             "keys": [[3, 2, 0, 0, 0, 0, 0, 1], [1, 0, 0, 0, 0, 0, 0, 1], [2, 1, 0.5, 0, 0, 0.7071, 0, 0.7071]]},
                            {"pfx": "gp_fx_fireplume_01", "t": 1, "dur": 2}]}
        X.apply(self.mod, spec)
        lines = self.pak.with_name(f"{self.song}.extras.edfx").read_text(encoding="utf-8").splitlines()[2:]
        self.assertTrue(lines[0].startswith("native model 1000 4000 "), lines)
        keys = lines[1:4]
        self.assertTrue(all(re.match(r"^nkey \d+(?: -?[0-9.]+){7}$", k) for k in keys), keys)
        self.assertEqual([int(k.split()[1]) for k in keys], [1000, 2000, 3000])
        self.assertEqual([float(v) for v in keys[1].split()[2:]], [1.0, 0.5, 0.0, 0.0, 0.7071, 0.0, 0.7071])
        self.assertTrue(lines[4].startswith("native pfx "), lines)
        with self.assertRaises(ValueError):
            X.plan(self.song, {"objects": [{"pfx": "x", "keys": [[1, 2, 3]]}]})

    def test_sources_do_not_collide(self):
        # Blender ("x") y DE Studio ("s") tienen nombres y .edfx propios: uno no borra al otro
        X.apply(self.mod, SPEC)
        X.apply_pak(self.pak, self.song, {"objects": [{"model": MODEL, "from": "global", "t": 0, "dur": 1}]}, None, "s")
        keys = {e.fullname for e in self.entries()}
        x_mesh = qbkey("models" + BS + X.extra_path(self.song, 0, ".skin"))
        s_mesh = qbkey("models" + BS + X.extra_path(self.song, 0, ".skin", "s"))
        self.assertTrue({x_mesh, s_mesh} <= keys)
        s_edfx = X.edfx_path(self.pak, self.song, "s")
        self.assertEqual(s_edfx.name, f"{self.song}.studio.edfx")
        self.assertIn("song:" + X.extra_path(self.song, 0, ".skin", "s"), s_edfx.read_text(encoding="utf-8"))
        X.apply_pak(self.pak, self.song, None, None, "s")
        keys = {e.fullname for e in self.entries()}
        self.assertIn(x_mesh, keys)
        self.assertNotIn(s_mesh, keys)
        self.assertFalse(s_edfx.exists())
        self.assertTrue(X.edfx_path(self.pak, self.song).exists())

    def test_bad_specs(self):
        with self.assertRaises(ValueError):
            X.plan(self.song, {"objects": [{"t": 1}]})
        with self.assertRaises(ValueError):
            X.plan(self.song, {"objects": [{"pfx": "x", "dur": 0}]})
        with self.assertRaises(KeyError):
            X.take_model(GLOBAL.read_bytes(), "no/existe.skin")


if __name__ == "__main__":
    unittest.main()
