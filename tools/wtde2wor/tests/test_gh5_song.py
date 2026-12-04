"""Guitar Hero 5 -> WoR: formato de notas y camaras (sin archivos del juego)."""
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gh5_song as g  # noqa: E402
from wt_chart import qbkey  # noqa: E402


def seccion(nombre, tipo, tam, datos):
    return struct.pack(">4I", qbkey(nombre), len(datos) // tam, qbkey(tipo), tam) + datos


class Gh5(unittest.TestCase):
    def test_bateria_experta_pasa_a_9_bytes(self):
        golpes = struct.pack(">IHBB", 1000, 100, 0x64, 0) + struct.pack(">IHBB", 1500, 100, 0x20, 31)
        guitarra = struct.pack(">IHBB", 1000, 200, 1, 31)
        nota = (struct.pack(">4I", 0x40A000D2, qbkey("x"), 2, qbkey("note")) + bytes(12)
                + seccion("drumsexpertinstrument", "gh5_instrument_note", 8, golpes)
                + seccion("guitarexpertinstrument", "gh5_instrument_note", 8, guitarra))
        wor = g.note_a_wor(nota)
        self.assertEqual(struct.unpack_from(">I", wor)[0], 0x40C001A3)
        s = g.secciones(wor)
        self.assertEqual(s[qbkey("drumsexpertinstrument")],
                         (qbkey("gh6_expert_drum_note"), 9, golpes[:8] + b"\0" + golpes[8:] + b"\0"))
        self.assertEqual(s[qbkey("guitarexpertinstrument")][2], guitarra)

    def test_camara_de_clip_solo_con_su_clip(self):
        def c(*x):
            return struct.pack(">IHB", *x)
        clip = [(1000, 4000, {0})]
        bien = c(1000, 2000, 3) + c(5000, 2000, 33)
        self.assertEqual(g.momento_valido(bien + c(1000, 2000, 4) + c(9000, 1000, 3) + c(9000, 1000, 61), clip), bien)


if __name__ == "__main__":
    unittest.main()
