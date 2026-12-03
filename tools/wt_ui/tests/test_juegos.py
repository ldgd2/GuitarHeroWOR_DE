"""Simula los otros juegos de la familia a partir de World Tour: se le quita lo que, segun las listas de nombres del SDK,
cada juego no tiene. Comprueba que con World Tour de base salen todas las piezas y que sin el solo caen las afectadas.

    set GHWT_DATA=<carpeta de World Tour>  &&  python tools/wt_ui/tests/test_juegos.py
"""
import os
import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]
import piezas  # noqa: E402
from juego import Juego, reconoce  # noqa: E402
from port_ghwt_ui import WOR_DATA, load_keys  # noqa: E402
from wor_pak import read_pak  # noqa: E402

WT = os.environ.get("GHWT_DATA")
PAUSA = {"menu_pause_bg", "menu_pause_bg_overlay"}
NO_TIENE = {
    "metallica": PAUSA | {"new_bio_bg", "setlist_B_list_divider_R", "song_complete_leather_shape"},
    "smash_hits": PAUSA | {"dialog_bg_menu", "dialog_fail_BG", "new_bio_bg", "new_bio_textbg", "scrolling_bar_bg",
                           "setlist_B_BG_runnerL", "setlist_B_BG_runnerR", "song_complete_leather_shape",
                           "leather_strips_title"},
    "van_halen": PAUSA | {"fontgrid_text_A11_Large", "new_bio_bg", "setlist_B_BG_runnerL", "setlist_B_BG_runnerR",
                          "setlist_B_list_divider_R", "song_complete_leather_shape", "leather_strips_title"},
}


class Recortado(Juego):
    def __init__(self, ident, data, base=None):
        super().__init__(ident, data, base)
        self.f["escenario"]["zona"] = "z_diner"       # un escenario sin las pantallas del menu
        self.fuera = NO_TIENE[ident]

    def propio(self, tipo, nombre, *paks):
        return None if nombre in self.fuera else super().propio(tipo, nombre, *paks)


@unittest.skipUnless(WT, "falta GHWT_DATA")
class Juegos(unittest.TestCase):
    keys = load_keys()

    def haz(self, j):
        t = piezas.Taller(j, WOR_DATA, self.keys, zonas=False)
        return t, piezas.construye(t)

    def test_reconoce(self):
        self.assertEqual(reconoce(Path(WT)), "world_tour")

    def test_con_base(self):
        for i in NO_TIENE:
            with self.subTest(i):
                t, estado = self.haz(Recortado(i, Path(WT), Juego("world_tour", Path(WT))))
                self.assertFalse({k: v for k, v in estado.items() if v})
                self.assertTrue(t.juego.prestado)

    def test_sin_base(self):
        caen = {"metallica": {"escenario", "pausa", "creador", "sala", "lista", "resultados", "estadisticas"},
                "smash_hits": {"escenario", "dialogos", "pausa", "creador", "sala", "lista", "fallo", "resultados",
                               "estadisticas"}}
        for i, malas in caen.items():
            with self.subTest(i):
                t, estado = self.haz(Recortado(i, Path(WT)))
                self.assertEqual({k for k, v in estado.items() if v}, malas, estado)
                # nada de una pieza caida se queda a medias
                self.assertNotIn("data/pak/songlist.pak.xen", t.archivos)
                self.assertNotIn("qb/wt_setlist.qb.xen", t.archivos)
                self.assertNotIn("qb/uidesc_pause_menu.qb.xen", t.archivos)
                p = t.juego.prefijo
                self.assertTrue(f"qb/{p}_apagado.qb.xen" in t.archivos)
                self.assertFalse(f"qb/{p}_setlist.qb.xen" in t.archivos)
                nombres = {e.name for e in read_pak(t.archivos[f"data/pak/{p}_frontend.pak.xen"])[0]}
                self.assertFalse(piezas.qbkey(f"{p}_pause_banner") in nombres)

    def test_partes(self):
        """Cada archivo tiene su parte y dos temas no comparten ningun nombre propio."""
        t, _ = self.haz(Juego("world_tour", Path(WT)))
        self.assertEqual(set(t.partes.values()), {"comun", *piezas.PARTES})
        self.assertEqual(set(t.partes), set(t.archivos))
        self.assertEqual(t.partes["data/pak/songlist.pak.xen"], "setlist")
        self.assertEqual(t.partes["qb/uidesc_solo_play_rock_meter.qb.xen"], "hud")
        o, _ = self.haz(Recortado("metallica", Path(WT), Juego("world_tour", Path(WT))))
        mias = {r for r in t.archivos if "uidesc" not in r and "gp_fx" not in r and "data/pak/" not in r}
        self.assertFalse(mias & set(o.archivos))
        a, b = ({e.name for e in read_pak(x.archivos[f"data/pak/{x.juego.prefijo}_frontend.pak.xen"])[0]} for x in (t, o))
        self.assertLessEqual(len(a & b), 1)         # solo la entrada .last
        # lo que las plantillas piden esta en el pak con el nombre nuevo
        self.assertFalse(any(piezas.qbkey("wt_dialog_bg").to_bytes(4, "big") in d for r, d in o.archivos.items()
                             if r.startswith("qb/uidesc_")))

    def test_sin_letras_solo_imagenes(self):
        j = Recortado("van_halen", Path(WT))
        j.f["nombres"] = {}
        self.assertEqual({k for k, v in self.haz(j)[1].items() if not v}, {"iconos", "carga"})


if __name__ == "__main__":
    unittest.main()
