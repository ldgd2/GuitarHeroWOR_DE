"""Pruebas de la conversion de animacion y camaras de la familia de World Tour.

  python -m unittest discover -s tools/wtde2wor/tests -v
Las que necesitan datos del juego (anim/, tools/extraer_anim.py) se saltan si no estan.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import numpy as np  # noqa: E402

import anim_origen  # noqa: E402
import camaras_wt as C  # noqa: E402
import pose  # noqa: E402
import revisa_anim  # noqa: E402
import ska_bateria  # noqa: E402
from ska_convert import aligera, read_ska, write_wor_ska  # noqa: E402
from wor_song import BATERISTA, MUSICO  # noqa: E402
from wt_chart import qbkey  # noqa: E402

WT = anim_origen.ANIM / "wt"
con_datos = unittest.skipUnless((WT / "juego.json").is_file(), "falta ani/wt (tools/extraer_anim.py)")


def clave(x) -> int:
    return x if isinstance(x, int) else qbkey(x)


class Camaras(unittest.TestCase):
    def test_sin_huecos_ni_solapes(self):
        auto, _ = C.pistas([(500, 2000, 28), (2500, 1000, 10), (9000, 3000, 43)], [], {}, 20000)
        self.assertEqual(auto[0][0], 0)
        for a, b in zip(auto, auto[1:]):
            self.assertEqual(a[0] + a[1], b[0])
        self.assertEqual(auto[-1][0] + auto[-1][1], 20000)
        self.assertTrue(all(c[2] in C.AUTOCUT for c in auto))

    def test_movil_se_conserva_si_el_musico_toca(self):
        auto, _ = C.pistas([(0, 3000, 10), (3000, 3000, 10)], [], {"guitarist": [(3000, 6000)]}, 6000)
        self.assertEqual([c[2] for c in auto], [10, 8])

    def test_camara_de_clip_solo_con_su_clip(self):
        cortes = [(0, 4000, 3), (4000, 4000, 3)]
        auto, mom = C.pistas(cortes, [(0, 4000, {0})], {}, 8000)
        self.assertEqual(mom, [(0, 4000, 3)])
        self.assertTrue(all(c[2] not in C.CLIP for c in auto))

    def test_cortes_mucho_despues_del_final(self):
        auto, _ = C.pistas([(0, 3000, 28), (3000, 2000, 8), (272140915, 2000, 8)], [], {}, 10000)
        self.assertEqual(auto[-1][0] + auto[-1][1], 10000)


class Precarga(unittest.TestCase):
    def test_cada_musico_en_su_bloque(self):
        """Los bucles van en el bloque de 50 de su musico; todos seguidos, solo se mueve el guitarrista."""
        import struct

        from band_loops import MUSICOS, evento
        from wor_song import bucles_sin_precargar, perf_blocks, rebuild_perf_lists, wor_role_loops
        eventos = [evento(0, m, next(iter(wor_role_loops()[qbkey(m)]))) for m in MUSICOS]
        perf = struct.pack(">III", 0, 0, 4) + bytes(16) + b"".join(
            struct.pack(">III", i, 1, 0xB4FAD560) + bytes(1000) for i in range(4))
        self.assertEqual(len(bucles_sin_precargar(perf, eventos)), 6)
        nuevo = rebuild_perf_lists(perf, eventos)
        self.assertEqual(bucles_sin_precargar(nuevo, eventos), [])
        self.assertEqual([bool(b) for b in perf_blocks(nuevo)[0]], [True, True, True, False, False])


@con_datos
class Animaciones(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.o = anim_origen.origenes()

    def test_baterista(self):
        esq = pose.Esqueleto(self.o.archivo(clave(BATERISTA)))
        s = read_ska(self.o.archivo(qbkey("D_Andy_BYOB_Fullsong_01")))
        self.assertTrue(ska_bateria.es_de_wt(s))
        r = read_ska(write_wor_ska(aligera(ska_bateria.a_wor(s, esq))))
        self.assertFalse(ska_bateria.es_de_wt(r))
        wor = revisa_anim.esqueletos()[1]       # se mide con el montaje de WoR, que es donde se va a ver
        for lado in "LR":
            self.assertLess(max(pose.alcance(wor, r, lado, "slave", paso=0.5)), 1.05)

    def test_manos_sueltas_coinciden_con_la_palma(self):
        """En un final sin tocar, el objetivo suelto esta donde la animacion pone la mano (convencion de pose.py)."""
        esq = pose.Esqueleto(self.o.archivo(clave(MUSICO)))
        s = read_ska(self.o.archivo(qbkey("g_jimi_win_01")))
        for f in (30, 200, 400):
            d = np.linalg.norm(pose.mundo(esq, s, 10, f)[1] - pose.mundo(esq, s, 126, f)[1])
            self.assertLess(d, 0.05)

    def test_aligerar_no_se_nota_y_cuenta_claves(self):
        s = read_ska(self.o.archivo(qbkey("g_jimi_win_01")))
        esq = pose.Esqueleto(self.o.archivo(clave(MUSICO)))
        antes = [pose.mundo(esq, s, 10, f)[1] for f in range(0, 600, 37)]
        r = read_ska(write_wor_ska(aligera(s)))
        self.assertEqual(r.quat_frames, sum(map(len, r.quats.values())) & 0xFFFF)
        self.assertEqual(r.trans_frames, sum(map(len, r.trans.values())) & 0xFFFF)
        for f, a in zip(range(0, 600, 37), antes):
            self.assertLess(np.linalg.norm(pose.mundo(esq, r, 10, f)[1] - a), 0.006)


if __name__ == "__main__":
    unittest.main()
