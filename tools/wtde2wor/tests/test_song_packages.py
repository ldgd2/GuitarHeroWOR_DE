"""El registro de canciones en C++ (re-wor/src/mods/song_packages.cpp) frente a las herramientas de Python, que ya estan
probadas en el juego: los .qb, los textos y los paks tienen que salir identicos.

  cmake --build re-wor/out/build/win-amd64-relwithdebinfo --target song_packages_test
  python -m unittest discover -s tools/wtde2wor/tests -v
Se saltan si falta el programa o los datos del juego.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1])]

import build_customs as B  # noqa: E402
import song_extras as X  # noqa: E402
from qb_io import QbMember  # noqa: E402
from song_package import AUDIO, Cancion, escribe  # noqa: E402
from wor_pak import PakEntry, dechnk, read_pak, write_pak  # noqa: E402

ROOT = HERE.parents[2]
EXE = ROOT / "re-wor/out/build/win-amd64-relwithdebinfo/song_packages_test.exe"
ASSETS = ROOT / "re-wor/assets"
GAME = "Guitar Hero Pruebas"
SONGS = [Cancion("t_uno", "Canción Ñandú \"A\"", "Artista Ä", 1999, 200, GAME),
         Cancion("t_dos", "Dos", "", 2001, 61)]


@unittest.skipUnless(EXE.is_file() and (ASSETS / "data/pak/qb.pab.xen").is_file(), "falta song_packages_test o assets")
class Paquetes(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.mods = Path(self._t.name)
        ents = [PakEntry(B.qbkey(".note"), 1, 2, 3, 0, 0, b"nota" * 9)]
        for c in SONGS:
            c.dir = self.mods / "songs" / "pruebas" / c.id[2:]
            escribe(c)
            c.data.mkdir()
            c.pak.write_bytes(write_pak(ents))
            for a in AUDIO:
                (c.data / f"{c.id}{a}").write_bytes(b"x")

    def run_exe(self, *a, ok=True) -> str:
        r = subprocess.run([str(EXE), *map(str, a)], capture_output=True)
        out = r.stdout.decode("utf-8", "replace").replace("\r", "")
        if ok:
            self.assertEqual(r.returncode, 0, out)
        return out

    def test_lista_igual_que_python(self):
        cache = self.mods / "cache"
        out = self.run_exe("list", self.mods, ASSETS / "data/pak", cache)
        self.assertIn("2 canciones anadidas", out)
        import register_song
        tmpl = register_song.template_entry()
        entries, lines = [], []
        orden = sorted(SONGS, key=lambda c: c.dir.name)
        for c in orden:
            st, ln = B.props_entry(tmpl, c.id, _Info(c), c.duration)
            if c.game:
                st.members.append(QbMember("qskey", B.qbkey("album_title"), B.qskey(B.BS + "L" + c.game)))
                ln.append(f'{B.qskey(B.BS + "L" + c.game):08x} "{B.BS}L{c.game}"')
            entries.append(st)
            lines += ln
        pak, pab = B.patch_qb_pab(ASSETS, entries, [c.id for c in orden])
        self.assertEqual(dechnk((cache / "qb.pak.xen").read_bytes()), pak)
        self.assertEqual(dechnk((cache / "qb.pab.xen").read_bytes()), pab)
        for f in B.QS_FILES:
            self.assertEqual(dechnk((cache / f).read_bytes()), dechnk(B.patch_qs(ASSETS / "data/pak" / f, lines)), f)
        # segunda vez: nada cambia ni se copia la partida
        self.assertEqual(self.run_exe("list", self.mods, ASSETS / "data/pak", cache).strip(), "7 archivos")

    def test_orden_estable(self):
        cache = self.mods / "cache"
        self.run_exe("list", self.mods, ASSETS / "data/pak", cache)
        c = Cancion("t_aaa", "Va al final", "", 2000, 10, dir=self.mods / "songs" / "pruebas" / "aaa")
        escribe(c)
        c.data.mkdir()
        c.pak.write_bytes(SONGS[0].pak.read_bytes())
        for a in AUDIO:
            (c.data / f"{c.id}{a}").write_bytes(b"x")
        self.assertIn("copia de la partida", self.run_exe("list", self.mods, ASSETS / "data/pak", cache))
        orden = [x for x in (cache / "orden.txt").read_text(encoding="utf-8").split("\n") if x and x[0] != "#"]
        self.assertEqual(orden, ["t_dos", "t_uno", "t_aaa"])

    def test_errores_claros(self):
        (SONGS[0].data / "t_uno_2.fsb.xen").unlink()
        out = self.run_exe("scan", self.mods, ok=False)
        self.assertIn("uno: falta data/t_uno_2.fsb.xen", out)
        self.assertIn("2 canciones, 1 con errores", out)

    def test_modelos_igual_que_python(self):
        c = SONGS[0]
        m = c.data / "models"
        m.mkdir()
        for n in ("a", "b"):
            (m / f"{n}.mdl").write_bytes(n.encode() * 5000)
            (m / f"{n}.tex").write_bytes(n.encode() * 333)
        self.run_exe("pak", self.mods, c.id, self.mods / "cache")
        X.SOURCES["m"] = "models"
        self.addCleanup(X.SOURCES.pop, "m")
        pares = [X.load_files(m / f"{n}.mdl", m / f"{n}.tex") for n in ("a", "b")]
        self.assertEqual((self.mods / "cache" / c.pak.name).read_bytes(),
                         X.put_models(c.pak.read_bytes(), c.id, pares, "m"))
        self.assertEqual(len(read_pak(c.pak.read_bytes())[0]), 1, "el pak original no se toca")

    def test_data_q(self):
        c = SONGS[0]
        (c.data / "models").mkdir()
        (c.data / "models/cubo.mdl").write_bytes(b"m")
        (c.data / "models/cubo.tex").write_bytes(b"t")
        (c.data / "models/data.q").write_text(
            "// prueba\n"
            "model name = cubo file = 'cubo' t = 10 dur = 4 pos = (0, 1.5, 2)\n"
            "move name=cubo t=12 pos=(2, 1.5, 2)\n"
            "spin name = cubo speed = 45   # gira\n"
            "particles asset = 'gp_fx_fireplume_01' t = 12 dur = 4 pos = (2,0,0)\n"
            "fx type = flash t = 30 dur = 0.5\n", encoding="utf-8")
        out = self.run_exe("edfx", self.mods, c.id).split("\n")
        self.assertEqual(out[:2], ["EDFX 1", "song t_uno"])
        self.assertEqual(out[2], "native model 10000 4000 0 1.5 2 0 0 0 1 1 1 1 0 0 0 "
                                 "song:re_extras/t_uno/m_t_uno_0.mdl".replace("/", B.BS))
        claves = [x.split() for x in out if x.startswith("nkey")]
        self.assertEqual((claves[0][1], claves[-1][1]), ("10000", "14000"))
        doce = next(k for k in claves if k[1] == "12000")
        self.assertEqual(doce[2:5], ["2", "1.5", "2"])
        self.assertAlmostEqual(float(doce[6]), 0.7071, 3)      # 2 s a 45 grados/s = 90 grados en y
        self.assertIn("fx flash 30000 500 1", out)
        (c.data / "models/data.q").write_text("\nmodel file = 'cubo' t = 1 tamano = 3\n", encoding="utf-8")
        self.assertIn("linea 2: model no tiene ningun parametro tamano", self.run_exe("edfx", self.mods, c.id, ok=False))

    def test_obj_a_wor(self):
        import obj_a_wor
        import wor_model as W
        from PIL import Image
        d = self.mods / "obj"
        d.mkdir(parents=True)
        Image.new("RGB", (16, 16), (200, 20, 20)).save(d / "piel.png")
        (d / "c.mtl").write_text("newmtl piel\nmap_Kd piel.png\nnewmtl liso\nKd 0 1 0\n")
        (d / "Cosa.obj").write_text("mtllib c.mtl\nv 0 0 0\nv 100 0 0\nv 100 100 0\nv 0 100 0\nvt 0 0\nvt 1 0\nvt 1 1\nvt 0 1\n"
                                    "usemtl piel\nf 1/1 2/2 3/3 4/4\nusemtl liso\nf -4 -3 -2\n")
        sal = obj_a_wor.convierte(d / "Cosa.obj", SONGS[0].data / "models", 0.01)
        self.assertEqual([f.name for f in sal], ["cosa_piel.mdl", "cosa_liso.mdl"])
        m = W.read_mdl(sal[0].read_bytes())
        self.assertEqual((len(m.pos), len(m.tris), m.pos[2]), (4, 2, (1.0, 1.0, 0.0)))
        (SONGS[0].data / "models/data.q").write_text("model file = 'cosa_piel' t = 1 dur = 2\n")
        self.assertIn("native model 1000 2000", self.run_exe("edfx", self.mods, SONGS[0].id))


class _Info:
    def __init__(self, c: Cancion):
        self.name, self.title, self.artist, self.year = c.id, c.title, c.artist, str(c.year)


if __name__ == "__main__":
    unittest.main()
